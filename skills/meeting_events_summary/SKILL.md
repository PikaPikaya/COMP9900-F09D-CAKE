---
name: meeting-summary
description: Refresh schedule conflict detection from emails, then show the full report
tools:
  - run
  - meeting_summary
---
Detect schedule conflicts from recent emails and show the full report.

## Steps

1. **Run the detection script** to refresh `data/meetings.md` with the latest emails:
   ```
   run("uv run cron/detect_schedule_conflicts.py")
   ```
   Wait for it to complete. If it exits with an error, report the error to the user and stop.

2. **Call `meeting_summary()`** to read and display the updated report.

## Rules

- Always run the script first — never skip to `meeting_summary()` directly, as the data may be stale.
- Return the entire `meeting_summary()` output to the user as-is — do NOT summarise, truncate, or paraphrase.
- Do NOT reply with only "Done" / "Completed" / "Here is your summary".
- Your final message MUST be the actual report returned by `meeting_summary()`.

## When no data is found after the script runs:
- The tool message explains why and what to run next.
- Return that message verbatim.

## When conflicts are present:
- The tool output already groups them by severity (🔴 High / 🟡 Medium / 🔵 Low).
- Do NOT reorder or filter the output.

## When no conflicts are present:
- The tool output shows a brief event list with an "All clear" notice.
- Return it as-is.
