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

