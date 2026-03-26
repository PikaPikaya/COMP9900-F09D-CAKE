---
name: urgent-detection-result
triggers:
  - tool: run
    command_pattern: ["*cron/detect_urgent_emails.py*", "*cron\\detect_urgent_emails.py*"]
---

<system-reminder>
Urgent email detection script completed. Parse the output for key metrics:
- "Checked X emails (Y filtered as self-sent/automated)"
- "Detected N urgent emails" or "No new urgent emails"
- "Sent N Telegram notifications" or "No notifications sent"
- "Weekly summary saved to memory key: weekly-stats-YYYY-wWW" (if --generate-weekly flag was used)

Surface these results to the user in a concise summary.
</system-reminder>
