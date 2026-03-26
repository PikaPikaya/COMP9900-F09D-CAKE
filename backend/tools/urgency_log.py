"""Urgency log helper tool for email-agent."""

from __future__ import annotations

from pathlib import Path


def _extract_key_block(memory_text: str, key: str) -> str:
    """Extract markdown block under `## key` until next heading."""
    lines = memory_text.splitlines()
    header = f"## {key}"
    start_idx = -1
    for i, line in enumerate(lines):
        if line.strip() == header:
            start_idx = i + 1
            break
    if start_idx == -1:
        return ""

    block = []
    for i in range(start_idx, len(lines)):
        line = lines[i]
        if i > start_idx and line.startswith("## "):
            break
        block.append(line)
    return "\n".join(block).strip()


def show_urgency_log(limit: int = 10) -> str:
    """Show recent urgency entries from memory key `urgent-log-recent`.

    Args:
        limit: Max number of entries to return (default: 10, max: 100)

    Returns:
        Human-readable markdown list of recent urgency entries.
    """
    if limit <= 0:
        limit = 10
    if limit > 100:
        limit = 100

    memory_file = Path("data/memory.md")
    if not memory_file.exists():
        return "No urgency log found: `data/memory.md` does not exist."

    memory_text = memory_file.read_text(encoding="utf-8")
    raw_block = _extract_key_block(memory_text, "urgent-log-recent")
    if not raw_block:
        return "No `urgent-log-recent` key found in memory."

    entries = []
    for line in raw_block.splitlines():
        line = line.strip()
        if not line or line.startswith("Memory:"):
            continue
        if "|" in line:
            parts = [p.strip() for p in line.split("|", 2)]
            if len(parts) == 3:
                entries.append(
                    {
                        "timestamp": parts[0],
                        "reason": parts[1],
                        "snippet": parts[2],
                    }
                )

    if not entries:
        return "No urgent entries available in `urgent-log-recent`."

    selected = entries[-limit:]
    lines = [f"Found {len(selected)} recent urgent item(s):", ""]
    for idx, item in enumerate(reversed(selected), 1):
        lines.append(f"{idx}. **{item['timestamp']}**")
        lines.append(f"   - Reason: {item['reason']}")
        lines.append(f"   - Snippet: {item['snippet']}")
        lines.append("")

    return "\n".join(lines).rstrip()

