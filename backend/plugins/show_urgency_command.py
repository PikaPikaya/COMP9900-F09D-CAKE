"""Intercept /show-urgency [N] and inject explicit tool-call instruction."""

from __future__ import annotations

from connectonion.core.events import after_user_input


@after_user_input
def handle_show_urgency_command(agent):
    """Parse `/show-urgency` command and preserve optional numeric argument.

    Why this exists:
    - Default skills plugin loads SKILL.md and replaces the user message.
    - Command args (e.g. `/show-urgency 20`) are not forwarded automatically.
    - This plugin converts the slash command into explicit instructions before
      skills plugin runs, preserving the user-provided limit.
    """
    messages = agent.current_session.get("messages", [])
    if not messages:
        return

    last = messages[-1]
    if last.get("role") != "user":
        return

    content = (last.get("content") or "").strip()
    if not content.startswith("/show-urgency"):
        return

    parts = content.split()
    limit = 10
    if len(parts) > 1 and parts[1].isdigit():
        limit = max(1, min(100, int(parts[1])))

    # Rewrite into plain instruction so generic skills replacement won't erase args.
    last["content"] = (
        f"Run `show_urgency_log(limit={limit})` and return the result to the user.\n"
        "Do not say only 'completed'; include the formatted urgency entries."
    )


show_urgency_command_plugin = [handle_show_urgency_command]

