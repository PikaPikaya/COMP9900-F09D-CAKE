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

Critical output rule:
- Do NOT reply with only "Done"/"Completed".
- Your final message MUST include the full briefing in the exact structure below.
- If there are no emails in the last 24 hours, output a Summary with 0 and omit empty sections.

Output (use this EXACT structure; fill in bracketed fields):
## Summary
[Total count] emails from [X] senders

## 🔴 High Priority (Urgent - needs immediate action)
1. **From [Sender]**: [Brief topic + action in ≤10 words]

## 🟡 Medium Priority (Action needed soon)
1. **From [Sender]**: [Brief topic + action in ≤10 words]

## 🟢 Low Priority (Can wait)
1. **From [Sender]**: [Brief topic + action in ≤10 words]

## ⚪ Automated/FYI (No action needed)
1. **From [Sender]**: [Brief topic + action in ≤10 words]

STRICT RULES:
- Each email gets exactly ONE line summary
- Maximum 10 words per summary (be extremely concise)
- Use priority indicators consistently (🔴 🟡 🟢 ⚪)
- Number each item within its priority section
- Format: **From [Sender]**: [concise summary]
- Skip empty priority sections
