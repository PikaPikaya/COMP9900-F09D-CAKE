---
name: contacts
description: Show frequent contacts from email interactions sorted by communication frequency
tools:
  - get_cached_contacts
---
Display the contact list from email interactions, sorted by frequency (most active first).

Rules:
1. Call `get_cached_contacts()` from the Gmail tool to fetch the contact list.
2. Present the output using the formatted layout below — do NOT return the raw tool output as-is.
3. Do NOT reply with only "Done" / "Here is your list" without the actual data.
4. Your final message MUST contain the formatted contact table.

## Output Format

Render the contacts as a structured report:

```
## Frequent Contacts

Last updated: <last_contact date of most recent entry>

| # | Name | Email | Freq | Type | Priority | Tags |
|---|------|-------|------|------|----------|------|
| 1 | John Doe | john@example.com | 15 | PERSON | high | colleague |
| 2 | Jane Smith | jane@example.com | 8  | PERSON | medium | client |
...

Total: N contacts  •  Top contact: <name> (<freq> interactions)
```

Formatting rules:
- Only show the top 20 by default; mention total count if more exist.
- Omit rows where type is NOTIFICATION and frequency ≤ 1 (noise).
- If `name` equals the email local-part (no real name), display the full email only.
- Truncate tags to the first 2 values if more than 2 are present.
- `notes` column is omitted from the table; only surface it if the user asks about a specific contact.

## Sections

After the table, add a brief **Highlights** block (2–4 lines max):

```
### Highlights
- Most frequent: <name> — <freq> interactions
- Recent contact: <name> (<last_contact date>)
- People contacts: N  |  Services: N  |  Notifications filtered: N
```

## Edge Cases

When no contacts file exists:
- Return: "No contact data found. Run `python cron/sync_gmail_inbox.py` to sync your inbox first."

When the contact list is empty after filtering:
- Return: "No significant contacts found yet. More interactions are needed to build your contact list."
