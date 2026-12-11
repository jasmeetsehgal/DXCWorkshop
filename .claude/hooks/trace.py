"""Ready-made hook: writes one line per tool call to .lab/trace.jsonl.

You do not need to change this file. It uses only the standard library, it never
blocks a call, and it never prints anything. Each line is numbered, so a hand-in
can point at one with [trace:57].
"""

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

LIMIT = 120


def short(text: object, limit: int = LIMIT) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 3] + "..."


def summarize(tool: str, tool_input: object) -> str:
    """A few words about the call. Never the content of a file."""
    if not isinstance(tool_input, dict):
        return ""
    if tool in ("Read", "Write", "Edit", "NotebookEdit"):
        return short(tool_input.get("file_path", ""))
    if tool == "Bash":
        return short(tool_input.get("command", ""))
    if tool in ("Glob", "Grep"):
        return short(tool_input.get("pattern", ""))
    parts = [f"{k}={v}" for k, v in tool_input.items() if isinstance(v, (str, int, float)) and len(str(v)) <= 40]
    return short(", ".join(parts))


def main() -> int:
    try:
        event = json.load(sys.stdin.buffer)  # Claude Code sends UTF-8, whatever this laptop uses
        if not isinstance(event, dict) or os.environ.get("NORTHLEAF_DOCTOR"):
            return 0
        trace = Path(__file__).resolve().parents[2] / ".lab" / "trace.jsonl"
        trace.parent.mkdir(parents=True, exist_ok=True)
        count = len(trace.read_text(encoding="utf-8").splitlines()) if trace.exists() else 0
        tool = str(event.get("tool_name", ""))
        entry = {
            "n": count + 1,
            "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "event": event.get("hook_event_name", ""),
            "tool": tool,
            "agent": event.get("agent_type") or "main",
            "summary": summarize(tool, event.get("tool_input")),
            "result_bytes": len(json.dumps(event.get("tool_response", ""))),
            "duration_ms": event.get("duration_ms"),
        }
        with trace.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(entry, sort_keys=True) + "\n")
    except Exception:  # a logging hook must never get in the way
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
