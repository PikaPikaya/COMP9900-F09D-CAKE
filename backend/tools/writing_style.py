"""Writing style tool for email-agent.

Provides get_writing_style() function to retrieve style guidelines
for specific recipients from data/writing_style.md.
"""

from __future__ import annotations

import re
from pathlib import Path


def get_writing_style(recipient_email: str) -> str:
    """Get writing style guidelines for a specific recipient.

    Use this tool before drafting emails to match your previous
    communication style with this recipient.

    Args:
        recipient_email: The recipient's email address (e.g., "alice@example.com")

    Returns:
        Writing style guidelines including greeting, closing, tone, and common phrases.
        Returns "No style found" if no previous communication exists.
    """
    if not recipient_email:
        return "Error: No recipient email provided."

    # Normalize email
    email = recipient_email.lower().strip()
    # Extract email from "Name <email>" format
    matches = re.findall(r"[\w.+-]+@[\w.-]+\.\w+", email)
    if matches:
        email = matches[0]

    # Load writing_style.md
    writing_style_file = Path("data/writing_style.md")
    if not writing_style_file.exists():
        return f"No writing style found for {email}. Use default professional style."

    content = writing_style_file.read_text(encoding="utf-8")
    lines = content.split("\n")

    # Find the section for this recipient
    target_header = f"## writing-style:{email}"
    start_idx = -1

    for i, line in enumerate(lines):
        if line.strip() == target_header:
            start_idx = i + 1
            break

    if start_idx == -1:
        return f"No writing style found for {email}. Use default professional style: greeting 'Hi {{name}},', closing 'Best regards,', semi-formal tone."

    # Extract content until next section
    style_lines = []
    for i in range(start_idx, len(lines)):
        line = lines[i]
        if line.startswith("## "):
            break
        style_lines.append(line)

    style_content = "\n".join(style_lines).strip()

    if not style_content:
        return f"No writing style found for {email}. Use default professional style."

    # Format the style information
    return f"""Writing style for {email}:

{style_content}

Follow these guidelines when drafting your email."""


# Export for use as a tool
__all__ = ["get_writing_style"]
