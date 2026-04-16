"""
Writing Style Plugin for email-agent.

Uses before_llm hook to remind the agent to call get_writing_style()
when drafting emails to specific recipients.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from connectonion.core.events import before_llm

if TYPE_CHECKING:
    from connectonion.core.agent import Agent


def _extract_email_from_text(text: str) -> str | None:
    """Extract email address from text like 'send to alice@example.com'."""
    matches = re.findall(r"[\w.+-]+@[\w.-]+\.\w+", text.lower())
    return matches[0] if matches else None


def _is_drafting_email(messages: list[dict]) -> tuple[bool, str | None]:
    """Check if the agent is currently drafting an email.

    Returns:
        Tuple of (is_drafting, target_email)
    """
    if not messages:
        return False, None

    # Check the last few messages for send/reply intent
    for msg in reversed(messages[-5:]):
        role = msg.get("role", "")
        content = msg.get("content", "")

        if role != "user":
            continue

        content_lower = content.lower() if content else ""

        # Check for send/reply keywords
        send_keywords = [
            "send email",
            "send an email",
            "write to",
            "email to",
            "send to",
            "draft",
            "compose",
        ]
        reply_keywords = ["reply to", "reply to", "respond to", "answer", "reply"]

        is_send = any(kw in content_lower for kw in send_keywords)
        is_reply = any(kw in content_lower for kw in reply_keywords)

        if is_send or is_reply:
            email = _extract_email_from_text(content)
            return True, email

    return False, None


@before_llm
def remind_writing_style(agent: Agent) -> None:
    """Remind the agent to call get_writing_style() when drafting emails.

    This hook runs before each LLM call and checks if the agent is
    drafting an email. If so, it injects a reminder to call get_writing_style()
    before drafting the email content.
    """
    messages = agent.current_session.get("messages", [])
    if not messages:
        return

    # Check if drafting an email
    is_drafting, target_email = _is_drafting_email(messages)

    if not is_drafting:
        return

    # Build reminder message
    if target_email:
        reminder = (
            f"[Writing Style Reminder]\n"
            f"You are drafting an email to {target_email}.\n"
            f'Before drafting, call `get_writing_style("{target_email}")` to get style guidelines.\n'
            f"Follow the guidelines when composing your email."
        )
    else:
        reminder = (
            "[Writing Style Reminder]\n"
            "You are drafting an email.\n"
            "Before drafting, call `get_writing_style(recipient_email)` to get style guidelines.\n"
            "Extract the recipient email from the user's request, then call the tool.\n"
            "Follow the guidelines when composing your email."
        )

    # Inject as a system message before the last user message
    # Find the position of the last user message
    last_user_idx = -1
    for i in range(len(messages) - 1, -1, -1):
        if messages[i].get("role") == "user":
            last_user_idx = i
            break

    if last_user_idx > 0:
        # Insert reminder as a system message before the user message
        messages.insert(
            last_user_idx,
            {
                "role": "system",
                "content": reminder,
            },
        )


# Export plugin
writing_style_plugin = [remind_writing_style]
