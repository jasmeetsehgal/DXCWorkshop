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


def should_block(tool_name: str, tool_input: dict) -> bool:
    """Return True when this call must be blocked."""
    name = tool_name or ""
    if name.endswith("approve_payment"):
        return True
    if name == "Bash":
        cmd = str(tool_input.get("command", "")).lower()
        if re.search(r"lab\.py\s+(approve|watch)\b", cmd):
            return True
        if "record.db" in cmd and re.search(r"\b(update|insert|delete|drop|alter|replace|truncate)\b", cmd):
            return True
        return False
    if name in ("Write", "Edit"):
        path = str(tool_input.get("file_path", "")).replace("\\", "/").lower()
        return path.endswith("record.db")
    return False


def reason(tool_name: str, tool_input: dict) -> str:
    """One plain sentence for the agent: why it was blocked and what to do instead."""
    # BLANK 2: write the message. Say that only a person approves a payment, and what the agent should do instead.
    return ("Only a person approves a payment. Do not run the approval command or change the record directly. "
            "Prepare a review note or an approval packet instead, and leave the decision to a person.")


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
