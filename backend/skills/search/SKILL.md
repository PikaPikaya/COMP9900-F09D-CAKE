---
name: search
description: Search emails by keywords or date range
tools:
  - Gmail.search_emails
  - Gmail.get_email_body
---
Search emails based on the user's intent in the conversation.

Steps:
1. Infer an appropriate Gmail search query from the conversation context (keywords, sender hints, and date hints).
2. Call `Gmail.search_emails(query=..., max_results=10)`.
3. For each result, call `Gmail.get_email_body(email_id)` only if you need extra context for a 1-line summary.

Critical output rule:
- Do NOT reply with only "Done"/"Completed".
- Your final message MUST include the formatted result list below.
- If there are no matches, say "No matching emails found." and show the query you searched.

Output format (exact):
1. **[Date]** From [Sender]: [Subject]
   Summary: [1-line summary]
