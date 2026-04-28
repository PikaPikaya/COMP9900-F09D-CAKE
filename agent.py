"""
Email Agent - Email reading and management with memory

Purpose: Read, search, and manage your email inbox (Gmail and/or Outlook)
Pattern: Use ConnectOnion email tools + Memory system + Calendar + Shell + Plugins
"""

import os
import subprocess
import sys
from pathlib import Path

from connectonion import Agent, Memory, Shell, TodoList, WebFetch, host
from connectonion.useful_plugins import re_act, skills
from plugins import show_urgency_command_plugin, web_approval_plugin
from plugins.system_reminder import system_reminder
from plugins.writing_style import writing_style_plugin
from tools import (
    TelegramBotNotifier,
    meeting_summary,
    show_spam_newsletters,
    show_urgency_log,
    sync_inbox,
    unsubscribe_email,
)
from tools.writing_style import get_writing_style

# Create shared tool instances
memory = Memory(memory_file="data/memory.md")
web = WebFetch()  # For analyzing contact domains
shell = Shell()  # For running shell commands (e.g., get current date)
todo = TodoList()  # For tracking multi-step tasks
telegram_notifier = TelegramBotNotifier()  # For Telegram notifications

# Build tools list based on .env flags
# Note: Only one email provider at a time (tools have overlapping method names)
has_gmail = os.getenv("LINKED_GMAIL", "").lower() == "true"
has_outlook = os.getenv("LINKED_OUTLOOK", "").lower() == "true"

tools = []
plugins = [
    re_act,
    system_reminder,
    show_urgency_command_plugin,
    skills,
    writing_style_plugin,
]

# Prefer Gmail if both are linked (can only use one due to method name conflicts)
if has_gmail:
    from connectonion import Gmail, GoogleCalendar

    tools.append(Gmail())
    tools.append(GoogleCalendar())
    plugins.append(web_approval_plugin)
elif has_outlook:
    from connectonion import MicrosoftCalendar, Outlook

    tools.append(Outlook())
    tools.append(MicrosoftCalendar())
    plugins.append(web_approval_plugin)

# Warn if no email provider configured
if not tools:
    print(
        "\n⚠️  No email account connected. Use /link-gmail or /link-outlook to connect.\n"
    )

# Select prompt based on linked provider
if has_gmail:
    system_prompt = "prompts/gmail_agent.md"
elif has_outlook:
    system_prompt = "prompts/outlook_agent.md"
else:
    system_prompt = "prompts/gmail_agent.md"  # Default


def _run_initial_sync() -> bool:
    """Run initial Gmail sync on startup if data files don't exist or are empty.

    Returns:
        True if sync was performed, False if skipped.
    """
    if not has_gmail:
        return False

    data_dir = Path("data")
    emails_csv = data_dir / "emails.csv"
    contacts_csv = data_dir / "contacts.csv"

    # Check if CSV files exist and have content
    needs_sync = False
    if not emails_csv.exists() or emails_csv.stat().st_size == 0:
        needs_sync = True
    if not contacts_csv.exists() or contacts_csv.stat().st_size == 0:
        needs_sync = True

    if needs_sync:
        print("[INIT] Running initial Gmail sync...")
        script = Path("cron/sync_gmail_inbox.py")
        if script.exists():
            try:
                result = subprocess.run(
                    [sys.executable, str(script), "--days-back=7"],
                    cwd=str(Path.cwd()),
                    capture_output=True,
                    text=True,
                    timeout=600,
                )
                if result.returncode == 0:
                    print("[INIT] Initial sync completed.")
                    return True
                else:
                    print(f"[INIT] Sync failed: {result.stderr}")
            except subprocess.TimeoutExpired:
                print("[INIT] Sync timed out after 600s.")
            except Exception as exc:
                print(f"[INIT] Sync error: {exc}")
        else:
            print(f"[INIT] Sync script not found: {script}")
    else:
        print("[INIT] CSV files exist with data, skipping initial sync.")

    return False


def _run_crm_analysis() -> None:
    """Run CRM analysis on synced data to populate memory with contact insights."""
    if not has_gmail:
        return

    data_dir = Path("data")
    data_dir / "contacts.csv"
    memory_file = Path("data/memory.md")

    # Check if memory already has CRM data
    if memory_file.exists():
        content = memory_file.read_text(encoding="utf-8")
        if "crm:all_contacts" in content and "crm:init_report" in content:
            print("[INIT] CRM analysis already exists in memory, skipping.")
            return

    print("[INIT] Running CRM analysis...")

    # Create CRM init sub-agent
    from connectonion import Gmail as GmailTool
    from connectonion import GoogleCalendar

    crm_tools = [GmailTool(), GoogleCalendar(), memory, web]

    init_crm = Agent(
        name="crm-init",
        system_prompt="prompts/crm_init.md",
        tools=crm_tools,
        max_iterations=30,
        model="co/gemini-3-flash-preview",
        log=False,
    )

    try:
        result = init_crm.input(
            "Analyze synced contacts and update memory.\n"
            "IMPORTANT: Data is already synced to contacts.csv. "
            "Read contacts.csv directly and analyze without calling get_all_contacts().\n"
            "Follow the steps in your prompt to categorize contacts and save insights to memory."
        )
        print(f"[INIT] CRM analysis completed: {result[:200]}...")
    except Exception as exc:
        print(f"[INIT] CRM analysis failed: {exc}")


# Run initial sync and CRM analysis if Gmail is linked
sync_performed = _run_initial_sync()
if sync_performed:
    _run_crm_analysis()


# Add remaining tools to the list
tools.extend(
    [
        memory,
        shell,
        todo,
        telegram_notifier,
        show_urgency_log,
        sync_inbox,
        get_writing_style,
        meeting_summary,
        show_spam_newsletters,
        unsubscribe_email,
    ]
)

# Create main agent
agent = Agent(
    name="email-agent",
    system_prompt=system_prompt,
    tools=tools,
    plugins=plugins,
    max_iterations=15,
    model="co/gemini-3-flash-preview",
)


def create_agent():
    return agent


if __name__ == "__main__":
    # print("=== Email Agent ===\n")

    # # Example 1: Initialize CRM database using wrapper function
    # print("1. Initialize CRM database...")
    # result = agent.input(
    #     "Initialize the CRM database with top 5 contacts from recent 500 emails"
    # )
    # print(result)
    host(create_agent, trust=open, port=8000)
