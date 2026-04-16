---
name: weekly-summary
description: Show this week's weekly-stats report from memory, or explain it's not generated yet.
tools:
  - show_weekly_summary
---
Return the current week's report from memory.

Rules:
1. Call `show_weekly_summary()`.
2. Return its output directly to the user.

Critical output rule:
- Do NOT reply with only "Done"/"Completed".
- Always return the report content or the "not generated yet" message.

