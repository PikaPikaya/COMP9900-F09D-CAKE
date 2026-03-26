---
name: gmail-sync-result
triggers:
  - tool: run
    command_pattern: ["*cron/sync_gmail_inbox.py*", "*cron\\sync_gmail_inbox.py*"]
---

<system-reminder>
Gmail inbox sync script completed. Parse the output for key metrics:
- "Synced: X new, Y updated. Total emails in cache: Z"

Surface this summary to the user in natural language.
</system-reminder>
