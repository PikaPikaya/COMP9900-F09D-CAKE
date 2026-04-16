---
name: meeting-summary
description: Show schedule conflicts and upcoming events extracted from emails via meetings.md
tools:
  - meeting_summary
---
Show the full schedule report from email-extracted events and conflict detection results.

Rules:
1. Call `meeting_summary()` exactly once to fetch the complete report.
2. Return the entire tool output to the user as-is — do NOT summarise, truncate, or paraphrase it.
3. Do NOT reply with only "Done" / "Completed" / "Here is your summary".
4. Your final message MUST be the actual report returned by the tool.

When no data is found:
- The tool message explains why and what to run next.
- Return that message verbatim.

When conflicts are present:
- The tool output already groups them by severity (🔴 High / 🟡 Medium / 🔵 Low).
- Do NOT reorder or filter the output.

When no conflicts are present:
- The tool output shows a brief event list with an "All clear" notice.
- Return it as-is.
