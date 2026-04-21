---
name: weekly-summary
description: Generate a weekly email summary by fetching the last 7 days of emails and producing a structured digest
tools:
  - search_emails
  - get_email_body
  - get_unanswered_emails
---
Generate a weekly digest of the user's inbox for the past 7 days.

## Steps

1. **`run("date")` — mandatory first call.** Use the result to confirm the current year, month, and day before constructing any query. Never skip this step.

2. Fetch this week's emails using relative syntax (no hardcoded dates):
   ```
   search_emails("newer_than:7d", max_results=50)
   ```

3. Fetch unanswered emails from the past 7 days:
   ```
   get_unanswered_emails(within_days=7, max_results=20)
   ```

4. Analyse the results and produce the report below. Do NOT return raw tool output — synthesise it.

## Output Format

```
## Weekly Email Summary — {Mon DD MMM} to {today}

### Overview
- Total emails received: N
- Unread: N
- Requiring reply: N

### 🔴 Needs Action
For each unanswered email (oldest first):
- [{subject}] from {sender} — {1-line summary} ({N days ago})

### 📋 Key Threads This Week
Top 3–5 notable threads (exclude newsletters/notifications):
- [{subject}] — {1-line summary}

### 📊 Activity by Sender
Top 3 most active senders this week:
1. {name/email} — N emails
2. ...

### ✅ Summary
2–3 sentence plain-English summary of the week's email activity and what needs attention.
```

## Rules

- **`run("date")` must be the very first tool call** — no exceptions.
- **Never use `after:YYYY/MM/DD` with a hardcoded date.** Use `newer_than:7d` (relative syntax) so the query is always correct regardless of when it runs.
- If `search_emails` returns no results, say so and suggest running `/sync-inbox` first.
- Do NOT call `show_weekly_summary()` — that reads a pre-generated cron report. This skill generates a live summary directly from Gmail.
- Omit sections that have no data (e.g. skip "Needs Action" if nothing is unanswered).
- Never reply with only "Done" or "Completed".
