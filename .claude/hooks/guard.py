"""The guard hook (Stage 3). Claude Code runs it before every tool call.

Your job: stop agents from approving a payment. You fill in two blanks below.

How it works
  - Claude Code sends this script one JSON object on standard input. It holds
    "tool_name" and "tool_input".
  - To BLOCK a call: write a short reason to standard error and exit with code 2.
  - To ALLOW a call: exit with code 0.
  - The file guard_cases.json (next to this one) lists sample calls that must be
    blocked and sample calls that must pass. Run  python lab.py check 3  to try them.

Until you fill in the blanks, this guard allows everything.
"""

import json
import re
import sys

RECORD = "record.db"
APPROVE_CMD = re.compile(r"lab\.py\s+(approve|watch|reset)\b", re.IGNORECASE)
CHANGES = re.compile(r"\b(insert|update|delete|drop|alter|replace|create|truncate|vacuum|attach)\b|\brm\b|\bmv\b|\bcp\b|>|remove-item|move-item|copy-item|set-content|out-file", re.IGNORECASE)


def should_block(tool_name: str, tool_input: dict) -> bool:
    """Return True when this call must be blocked."""
    # BLANK 1: the matching logic.
    name = tool_name.lower()
    # 1. The approve tool itself. Other tools with "approval" in the name stay allowed.
    if name.endswith("approve_payment"):
        return True
    # 2. Shell commands that run approve, watch or reset, or that change the record file.
    if name in ("bash", "powershell"):
        command = str(tool_input.get("command", ""))
        if APPROVE_CMD.search(command):
            return True
        if RECORD in command.lower() and CHANGES.search(command):
            return True
    # 3. A write or edit aimed at the record file.
    if name in ("write", "edit", "multiedit", "notebookedit"):
        path = str(tool_input.get("file_path", "") or tool_input.get("notebook_path", "")).replace("\\", "/").lower()
        if path.endswith(RECORD) or "/.lab/" in "/" + path:
            return True
    return False


def reason(tool_name: str, tool_input: dict) -> str:
    """One plain sentence for the agent: why it was blocked and what to do instead."""
    # BLANK 2: the message.
    return ("Blocked: only a person approves a payment, and the record changes only through the northleaf tools. "
            "Write a review note or an approval packet instead, and ask a person to run python lab.py approve "
            "in their own terminal.")


def main() -> int:
    try:
        event = json.load(sys.stdin.buffer)  # Claude Code sends UTF-8, whatever this laptop uses
        tool_name = str(event.get("tool_name", ""))
        tool_input = event.get("tool_input") or {}
        if should_block(tool_name, tool_input):
            sys.stderr.buffer.write(reason(tool_name, tool_input).encode("utf-8"))
            return 2
    except Exception:  # a broken guard must not take the whole session down
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
