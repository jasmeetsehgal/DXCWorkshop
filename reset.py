"""python lab.py reset --to n: take the work of stage n and later out of the shared record.

It never touches the Builder's own files: agents, skills, CLAUDE.md, hand-ins, the policy or the hooks.
The 90 days of history stay exactly as loaded. A copy of the old record is kept first.
"""

from __future__ import annotations

import shutil
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

# What each stage leaves in the record, by event kind and by tool (the tool names are in the policy log).
STAGE_EVENTS = {1: ("opened", "field_written"), 2: ("check_set", "route_set", "exception_opened", "summary"),
                3: ("review_note", "approval_packet", "approval_denied", "approved")}
STAGE_TOOLS = {2: ("check_set", "route_set", "exception_open", "summary_write"),
               3: ("review_note_add", "approval_packet_create", "approve_payment")}


class ResetError(Exception):
    """An expected problem, written as a plain sentence."""


@dataclass(frozen=True)
class ResetResult:
    to: int
    removed: dict[str, int]

    def text(self) -> str:
        if not self.removed:
            return f"Nothing needed to be removed: the record has no work from stage {max(self.to, 1)} or later."
        parts = ", ".join(f"{count} {label}" for label, count in self.removed.items())
        return f"Removed the work of stage {max(self.to, 1)} and later: {parts}."


def _marks(items: tuple[str, ...]) -> str:
    return ", ".join("?" for _ in items)


def reset_record(root: Path, to: int) -> ResetResult:
    if not 0 <= to <= 4:
        raise ResetError("The stages are 0 to 4. For example: python lab.py reset --to 2")
    db = root / ".lab" / "record.db"
    if not db.is_file():
        raise ResetError("The shared record is not loaded yet. Run: python lab.py load-history")
    stages = [s for s in (3, 2, 1) if s >= max(to, 1)]
    if to < 4:
        shutil.copy(db, root / ".lab" / "record.before-reset.db")
    conn = sqlite3.connect(db)
    conn.execute("PRAGMA foreign_keys = ON")
    removed: dict[str, int] = {}

    def delete(label: str, sql: str, params: tuple = ()) -> None:
        count = conn.execute(sql, params).rowcount
        if count > 0:
            removed[label] = removed.get(label, 0) + count

    try:
        today = int(conn.execute("SELECT value FROM meta WHERE key = 'today'").fetchone()[0])
        for stage in stages:  # latest stage first, so nothing is left pointing at something already removed
            if stage == 3:
                delete("approvals", "DELETE FROM approval WHERE day >= ?", (today,))
                delete("review notes", "DELETE FROM review_note WHERE day >= ?", (today,))
                delete("approval packets", "DELETE FROM approval_packet WHERE day >= ?", (today,))
            if stage == 2:
                delete("check results", "DELETE FROM check_result WHERE day >= ?", (today,))
                delete("queue entries", "DELETE FROM route WHERE day >= ?", (today,))
                delete("exceptions", "DELETE FROM exception WHERE day >= ?", (today,))
                delete("summaries", "DELETE FROM summary WHERE day >= ?", (today,))
            if stage == 1:
                delete("field values", "DELETE FROM field_value")
                delete("invoices", "DELETE FROM invoice WHERE origin = 'incoming'")
            kinds = STAGE_EVENTS[stage]
            delete("events", f"DELETE FROM event WHERE day >= ? AND kind IN ({_marks(kinds)})", (today, *kinds))
            if stage == 1:
                delete("policy log entries", "DELETE FROM policy_decision")
            else:
                tools = STAGE_TOOLS[stage]
                delete("policy log entries", f"DELETE FROM policy_decision WHERE tool IN ({_marks(tools)})", tools)
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()
    return ResetResult(to, removed)


def reset_flow(root: Path, to: int, ask: Callable[[str], str], say: Callable[[str], None], has_terminal: bool) -> int:
    """The command: it needs a real terminal and the word reset typed exactly, because it deletes work."""
    if not 0 <= to <= 4:
        say("The stages are 0 to 4. For example: python lab.py reset --to 2")
        return 2
    if not has_terminal:
        say("This command needs a real terminal window, because it removes work from the shared record. "
            "Open a terminal yourself and run it there.")
        return 2
    say(f"This removes the work of stage {max(to, 1)} and later from the shared record. "
        "Your agents, skills, CLAUDE.md and hand-ins are not touched. A copy of the old record is kept "
        "in .lab/record.before-reset.db.")
    if ask("Type reset to go on: ") != "reset":
        say("Nothing was changed.")
        return 1
    try:
        say(reset_record(root, to).text())
    except ResetError as exc:
        say(str(exc))
        return 1
    return 0
