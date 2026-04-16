"""
WebSocket approval plugin for email/calendar write actions.

This replaces terminal-based TUI approval flows so confirmations can be
handled entirely in the frontend.

Key features:
- Sends draft preview BEFORE approval UI (via @before_tools)
- Requires approval for write operations (via @before_each_tool)
"""

from typing import TYPE_CHECKING

from connectonion.core.events import before_each_tool, before_tools

if TYPE_CHECKING:
    from connectonion.core.agent import Agent


# Gmail write actions
EMAIL_WRITE_TOOLS = {"send", "reply"}

# Calendar write actions
CALENDAR_WRITE_TOOLS = {"create_event", "create_meet", "update_event", "delete_event"}

# Tool set that should always require frontend approval
FRONTEND_APPROVAL_TOOLS = EMAIL_WRITE_TOOLS | CALENDAR_WRITE_TOOLS


@before_tools
def send_draft_previews(agent: "Agent") -> None:
    """Send email draft previews before tool approval UI appears.

    This runs once per tool batch, before any tool_call starts executing,
    so the preview is visible before approval prompts.
    """
    if not agent.io:
        return

    messages = agent.current_session.get("messages", [])
    if not messages:
        return

    last_assistant = messages[-1]
    tool_calls = (
        last_assistant.get("tool_calls", []) if isinstance(last_assistant, dict) else []
    )
    if not tool_calls:
        return

    for tc in tool_calls:
        fn = tc.get("function", {})
        name = fn.get("name")
        if name not in EMAIL_WRITE_TOOLS:
            continue

        args_raw = fn.get("arguments", "{}")
        try:
            import json

            args = json.loads(args_raw) if isinstance(args_raw, str) else args_raw
        except Exception:
            args = {}

        _send_email_draft_preview(agent.io, name, args)


@before_each_tool
def require_frontend_approval(agent: "Agent") -> None:
    """
    Require approval from WebSocket frontend for sensitive operations.

    Behavior:
    - In hosted/web mode (`agent.io` exists): send `approval_needed` and block
      until frontend responds.
    - In non-web mode: no terminal prompt is shown, tool proceeds directly.
    """
    pending = agent.current_session.get("pending_tool")
    if not pending:
        return

    tool_name = pending.get("name")
    if tool_name not in FRONTEND_APPROVAL_TOOLS:
        return

    # Keep local CLI/non-web flows non-interactive (no TUI/input prompts).
    if not agent.io:
        return

    tool_args = pending.get("arguments", {})

    # Calendar preview is still sent here (no draft body formatting needed).
    if tool_name in CALENDAR_WRITE_TOOLS:
        _send_calendar_preview(agent.io, tool_name, tool_args)

    approval_msg = {
        "type": "approval_needed",
        "tool": tool_name,
        "arguments": tool_args,
        "description": _get_description(tool_name, tool_args),
    }
    agent.io.send(approval_msg)

    response = agent.io.receive()

    if response.get("type") == "io_closed":
        raise ValueError(
            f"Connection closed while waiting for approval of '{tool_name}'"
        )

    approved = response.get("approved", False)
    if approved:
        return

    feedback = response.get("feedback", "")
    mode = response.get("mode", "reject_hard")

    if mode == "reject_hard":
        agent.current_session["stop_signal"] = (
            feedback or f"User rejected tool '{tool_name}'."
        )
        raise ValueError(
            f"User rejected tool '{tool_name}'."
            + (f" Feedback: {feedback}" if feedback else "")
        )

    if mode == "reject_explain":
        raise ValueError(
            f"User wants explanation for tool '{tool_name}'."
            + (f" Context: {feedback}" if feedback else "")
        )

    raise ValueError(
        f"User rejected tool '{tool_name}'."
        + (f" Feedback: {feedback}" if feedback else "")
    )


def _send_email_draft_preview(io, tool_name: str, tool_args: dict) -> None:
    """Send email draft preview to frontend as an assistant message.

    This displays the draft content to the user before asking for approval.
    Uses 'assistant' event type because connectonion/react maps it to
    ChatItem(type='agent') for rendering in oo-chat.
    """
    if tool_name == "send":
        to = tool_args.get("to", "")
        cc = tool_args.get("cc", "")
        bcc = tool_args.get("bcc", "")
        subject = tool_args.get("subject", "(no subject)")
        body = tool_args.get("body", "")

        preview_lines = [
            "## Email Draft",
            "",
            "Please review this email before approval:",
            "",
            f"- **To:** {to}",
        ]
        if cc:
            preview_lines.append(f"- **CC:** {cc}")
        if bcc:
            preview_lines.append(f"- **BCC:** {bcc}")
        preview_lines.append(f"- **Subject:** {subject}")
        preview_lines.append("")
        preview_lines.append("**Body:**")
        preview_lines.append("")
        preview_lines.append(body)

        preview_text = "\n".join(preview_lines)
        io.send({"type": "assistant", "content": preview_text})

    elif tool_name == "reply":
        email_id = tool_args.get("email_id", "")
        body = tool_args.get("body", "")

        preview_lines = [
            "## Email Reply Draft",
            "",
            "Please review this reply before approval:",
            "",
            f"- **Replying to email:** {email_id}",
        ]
        preview_lines.append("")
        preview_lines.append("**Body:**")
        preview_lines.append("")
        preview_lines.append(body)

        preview_text = "\n".join(preview_lines)
        io.send({"type": "assistant", "content": preview_text})


def _send_calendar_preview(io, tool_name: str, tool_args: dict) -> None:
    """Send calendar event preview to frontend before asking for approval.

    This allows the user to review calendar event details before creation.
    Frontend will receive this as a 'calendar_event_preview' event.
    """
    if tool_name == "create_event":
        io.send(
            {
                "type": "calendar_event_preview",
                "action": "create",
                "title": tool_args.get("title", "Untitled"),
                "start_time": tool_args.get("start_time", ""),
                "end_time": tool_args.get("end_time", ""),
                "description": tool_args.get("description", ""),
                "attendees": tool_args.get("attendees", []),
            }
        )

    elif tool_name == "create_meet":
        io.send(
            {
                "type": "calendar_event_preview",
                "action": "create_meet",
                "title": tool_args.get("title", "Untitled"),
                "start_time": tool_args.get("start_time", ""),
                "duration": tool_args.get("duration", "30min"),
            }
        )

    elif tool_name == "update_event":
        io.send(
            {
                "type": "calendar_event_preview",
                "action": "update",
                "event_id": tool_args.get("event_id", ""),
                "updates": tool_args,
            }
        )

    elif tool_name == "delete_event":
        io.send(
            {
                "type": "calendar_event_preview",
                "action": "delete",
                "event_id": tool_args.get("event_id", ""),
            }
        )


def _get_description(tool_name: str, tool_args: dict) -> str:
    """Generate human-readable description of the action."""
    if tool_name == "send":
        to = tool_args.get("to", "unknown")
        subject = tool_args.get("subject", "(no subject)")
        return f"Send email to {to}: {subject}"

    elif tool_name == "reply":
        email_id = tool_args.get("email_id", "unknown")
        return f"Reply to email {email_id}"

    elif tool_name == "create_event":
        title = tool_args.get("title", "Untitled")
        start = tool_args.get("start_time", "")
        return f"Create calendar event: {title} at {start}"

    elif tool_name == "create_meet":
        title = tool_args.get("title", "Untitled")
        return f"Create Google Meet: {title}"

    elif tool_name == "update_event":
        event_id = tool_args.get("event_id", "unknown")
        return f"Update calendar event {event_id}"

    elif tool_name == "delete_event":
        event_id = tool_args.get("event_id", "unknown")
        return f"Delete calendar event {event_id}"

    return f"{tool_name} operation"


# Export as plugin (preview first, then approval)
web_approval_plugin = [send_draft_previews, require_frontend_approval]
