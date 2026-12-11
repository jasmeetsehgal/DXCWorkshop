"""Reading agent files and skill files: the header between the two --- lines, and the text after it.

Standard library only, so this reads the small part of YAML the lab needs:
`key: value`, a list written as `- item` lines or `[a, b]`, and folded text (`>` or `|`).
"""

from __future__ import annotations

import re
from pathlib import Path

Header = dict[str, "str | list[str]"]


def split_header(text: str) -> tuple[Header, str] | None:
    """Return (header, body), or None when the file has no header that opens and closes with ---."""
    lines = text.lstrip("﻿").splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    for end in range(1, len(lines)):
        if lines[end].strip() == "---":
            return _parse_header(lines[1:end]), "\n".join(lines[end + 1:])
    return None


def _scalar(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1]
    return value


def _parse_header(lines: list[str]) -> Header:
    header: Header = {}
    key: str | None = None
    for line in lines:
        match = re.match(r"^([A-Za-z][\w-]*):\s*(.*)$", line)
        if match and not line.startswith((" ", "\t")):
            key, value = match.group(1), match.group(2).strip()
            if value.startswith("[") and value.endswith("]"):
                header[key] = [_scalar(p) for p in value[1:-1].split(",") if p.strip()]
            elif value in (">", "|", ">-", "|-", ""):
                header[key] = [] if value == "" else ""
            else:
                header[key] = _scalar(value)
        elif key and line.strip():
            item = re.match(r"^\s*-\s+(.*)$", line)
            current = header.get(key)
            if item and isinstance(current, list):
                current.append(_scalar(item.group(1)))
            elif isinstance(current, str):
                header[key] = (current + " " + line.strip()).strip()
            elif isinstance(current, list) and not current:
                header[key] = line.strip()
    return header


def as_list(value: "str | list[str] | None") -> list[str]:
    """A tools or skills value is either 'a, b' or a list. Both give a list of names."""
    if value is None:
        return []
    parts = value if isinstance(value, list) else value.split(",")
    return [p.strip() for p in parts if p.strip()]


def tool_base(entry: str) -> str:
    """'mcp__northleaf__field_write' -> 'field_write'; 'Bash(git:*)' -> 'Bash'."""
    entry = entry.split("(", 1)[0].strip()
    return entry.rsplit("__", 1)[-1] if entry.startswith("mcp__") else entry


def read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def find_agent(root: Path, name: str) -> tuple[Path, Header, str] | None:
    """The agent file in .claude/agents whose header name is this name (the file name does not matter)."""
    folder = root / ".claude" / "agents"
    for path in sorted(folder.glob("*.md")) if folder.is_dir() else []:
        parsed = split_header(read_text(path) or "")
        if parsed and str(parsed[0].get("name", "")).strip().lower() == name:
            return path, parsed[0], parsed[1]
    return None
