---
name: inbox
description: Show unread emails from inbox
tools:
  - Gmail.search_emails
  - Gmail.get_email_body
---
Show all unread emails in the inbox.

Steps:
1. Call `Gmail.search_emails` with query `is:unread` (and a reasonable max_results, e.g. 20).
2. For each returned email, optionally call `Gmail.get_email_body(email_id)` only if you need more context for the 1-line summary.
3. **important**: list the UNREAD emails to user.

Critical output rule:
- Do NOT reply with only "Done"/"Completed".
- Your final message MUST include the results (the numbered list below), or explicitly say "No unread emails found."

Output:
- Numbered list.
- For each email, include exactly:
  - Sender
  - Subject
  - Brief 1-line summary
