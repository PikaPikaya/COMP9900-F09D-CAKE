---
name: show-spam-newsletter
description: Show detected spam and unwanted newsletters from email sync scans
tools:
  - show_spam_newsletters
---
Display the spam and newsletter detection report from inbox scans.

Rules:
1. Call `show_spam_newsletters()` to fetch the full report.
2. Return the entire tool output to the user as-is — do NOT summarise, truncate, or paraphrase.
3. Do NOT reply with only "Done" / "Completed" / "Here is your report".
4. Your final message MUST be the actual report returned by the tool.

When the user wants more items (e.g. "show me all"):
- Call `show_spam_newsletters(limit=25)` or higher as appropriate.

When no data is found:
- The tool message explains why and what to run next.
- Return that message verbatim.

Output key:
- 🚫  Spam — potentially harmful (phishing, scams, impersonation)
- 🛍️  Promotional — commercial marketing & sales newsletters
- 📰  Regular — digest, community updates, platform notifications
