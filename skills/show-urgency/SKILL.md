---
name: show-urgency
description: Show recent entries from memory key urgent-log-recent (default 10, or user-provided count).
tools:
  - show_urgency_log
---
Show recent urgency records from memory.

Rules:
1. Use `show_urgency_log(limit=...)` to fetch results.
2. Default to 10 items.
3. If the command includes a number (example: `/show-urgency 20`), use that number as `limit`.
4. Return the formatted results to the user directly.

Critical output rule:
- Do NOT reply with only "Done"/"Completed".
- Your final message MUST include the actual urgency entries (or an explicit "no entries" result).

When no urgency entries are found:
- Respond with: "No urgent emails detected. The Telegram bot will automatically alert you when new urgent items are found."
- Do NOT just say "No entries" or "No urgent items."
