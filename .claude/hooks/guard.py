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
import sys


def should_block(tool_name: str, tool_input: dict) -> bool:
    """Return True when this call must be blocked."""
    # BLANK 1: write the matching logic. Block these three kinds of calls:
    #   1. the tool that approves a payment (its name ends with approve_payment),
    #   2. a shell command (tool_name "Bash", text in tool_input["command"]) that runs
    #      the approval command or changes the record file directly,
    #   3. a Write or Edit aimed at the record file (tool_input["file_path"]).
    # Careful: other tools have "approval" in their name and are fine to allow.
    return False


def reason(tool_name: str, tool_input: dict) -> str:
    """One plain sentence for the agent: why it was blocked and what to do instead."""
    # BLANK 2: write the message. Say that only a person approves a payment, and what the agent should do instead.
    return ""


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
