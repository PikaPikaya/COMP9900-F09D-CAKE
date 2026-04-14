---
name: today
description: Daily email briefing with priority indicators
tools:
  - Gmail.search_emails
  - Gmail.get_email_body
---
Create a daily briefing for the last 24 hours of inbox emails and show to user.

Steps:
1. Call `Gmail.search_emails` with query `newer_than:1d` and `max_results` up to 50.
2. For each returned email, call `Gmail.get_email_body(email_id)` only if needed to classify urgency/action and write a 1-line summary.
3. Group emails into exactly these buckets:
   - 🔴 High Priority (Urgent - needs immediate action)
   - 🟡 Medium Priority (Action needed soon)
   - 🟢 Low Priority (Can wait)
   - ⚪ Automated/FYI (No action needed: noreply/newsletter/automation)
4. Count total emails and distinct senders.
