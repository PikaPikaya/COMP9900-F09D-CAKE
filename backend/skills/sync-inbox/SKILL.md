---
name: sync-inbox
description: Run sync_gmail_inbox once and show the sync result to the user.
tools:
  - sync_inbox
---
Run the local inbox sync job once and return the script result to the user.

Rules:
1. Call `sync_inbox()` and use its returned report as your final response.
2. Do NOT respond with only "Done"/"Completed".
3. Always include the report (successful metrics or an explicit error message).

Output:
- Return exactly the report from `sync_inbox()` (verbatim).

