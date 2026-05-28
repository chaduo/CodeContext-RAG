from __future__ import annotations

import re


def title_from_markdown(text: str, fallback: str) -> str:
    for line in text.splitlines():
        match = re.match(r"^#\s+(.+)", line.strip())
        if match:
            return match.group(1).strip()
    return fallback


def infer_asset_type(path: str) -> str:
    lowered = path.replace("\\", "/").lower()
    if "paper_notes" in lowered:
        return "paper_note"
    if "papers" in lowered:
        return "paper"
    if "experiment" in lowered:
        return "experiment"
    if "issue" in lowered:
        return "issue"
    if "meeting" in lowered:
        return "meeting_note"
    if lowered.endswith("readme.md"):
        return "readme"
    return "runbook"


def tags_from_path(path: str) -> list[str]:
    parts = path.replace("\\", "/").split("/")
    tags = []
    for part in parts[:-1]:
        if part and part not in {".", ".."}:
            tags.append(part)
    return tags

