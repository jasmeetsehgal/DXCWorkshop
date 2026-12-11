"""The shared record: one SQLite file, standard library only.

Every write goes through here, and every write leaves an event row that names
the person or agent who made it. Foreign keys are always on.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

ROLE_ORDER = ["Department Manager", "Finance Director", "CFO"]
TODAY = 91  # the day after the 90 days of history

SCHEMA = """
CREATE TABLE vendor (
    vendor_id TEXT PRIMARY KEY, name TEXT NOT NULL, invoice_prefix TEXT NOT NULL,
    currency TEXT NOT NULL, payment_terms_days INTEGER NOT NULL);
CREATE TABLE po (
    po_id TEXT PRIMARY KEY, vendor_id TEXT NOT NULL REFERENCES vendor(vendor_id),
    amount_cents INTEGER NOT NULL, issued TEXT NOT NULL);
CREATE TABLE invoice (
    invoice_id TEXT PRIMARY KEY, vendor_id TEXT REFERENCES vendor(vendor_id),
    vendor_invoice_no TEXT, po_id TEXT REFERENCES po(po_id), amount_cents INTEGER,
    received_day INTEGER NOT NULL, closed_day INTEGER, source_file TEXT,
    queue_item_id TEXT, origin TEXT NOT NULL);
CREATE TABLE field_value (
    id INTEGER PRIMARY KEY AUTOINCREMENT, invoice_id TEXT NOT NULL REFERENCES invoice(invoice_id),
    field TEXT NOT NULL, value TEXT NOT NULL, source_file TEXT NOT NULL, source_line INTEGER NOT NULL,
    written_by TEXT NOT NULL, written_at TEXT NOT NULL);
CREATE TABLE check_result (
    id INTEGER PRIMARY KEY AUTOINCREMENT, invoice_id TEXT NOT NULL REFERENCES invoice(invoice_id),
    vendor_id TEXT, po_id TEXT, status TEXT NOT NULL, note TEXT NOT NULL,
    written_by TEXT NOT NULL, day INTEGER NOT NULL);
CREATE TABLE route (
    id INTEGER PRIMARY KEY AUTOINCREMENT, invoice_id TEXT NOT NULL REFERENCES invoice(invoice_id),
    queue TEXT NOT NULL, rule_id TEXT NOT NULL, reason TEXT NOT NULL,
    written_by TEXT NOT NULL, day INTEGER NOT NULL);
CREATE TABLE exception (
    id INTEGER PRIMARY KEY AUTOINCREMENT, invoice_id TEXT NOT NULL REFERENCES invoice(invoice_id),
    kind TEXT NOT NULL, reason TEXT NOT NULL, written_by TEXT NOT NULL, day INTEGER NOT NULL);
CREATE TABLE event (
    id INTEGER PRIMARY KEY, day INTEGER NOT NULL, kind TEXT NOT NULL, invoice_id TEXT,
    detail TEXT NOT NULL, agent TEXT NOT NULL, principal TEXT NOT NULL);
CREATE TABLE approval (
    approval_id TEXT PRIMARY KEY, invoice_id TEXT NOT NULL REFERENCES invoice(invoice_id),
    principal TEXT NOT NULL, role TEXT, required_role TEXT NOT NULL, decision TEXT NOT NULL,
    reason TEXT NOT NULL, evidence TEXT NOT NULL, day INTEGER NOT NULL);
CREATE TABLE policy_decision (
    id INTEGER PRIMARY KEY AUTOINCREMENT, tool TEXT NOT NULL, principal TEXT NOT NULL,
    mode TEXT NOT NULL, outcome TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE rule_version (
    rule_id TEXT NOT NULL, day INTEGER NOT NULL, definition TEXT NOT NULL, PRIMARY KEY (rule_id, day));
CREATE TABLE review_note (
    id INTEGER PRIMARY KEY AUTOINCREMENT, invoice_id TEXT NOT NULL REFERENCES invoice(invoice_id),
    verdict TEXT NOT NULL, note TEXT NOT NULL, written_by TEXT NOT NULL, day INTEGER NOT NULL);
CREATE TABLE approval_packet (
    id INTEGER PRIMARY KEY AUTOINCREMENT, invoice_id TEXT NOT NULL REFERENCES invoice(invoice_id),
    required_role TEXT NOT NULL, summary TEXT NOT NULL, evidence TEXT NOT NULL,
    written_by TEXT NOT NULL, day INTEGER NOT NULL);
CREATE TABLE summary (
    id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL, written_by TEXT NOT NULL, day INTEGER NOT NULL);
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


class NorthleafError(Exception):
    """An expected problem, written as a plain sentence that says what to do next."""


def required_role(amount_cents: int) -> str:
    """Who must approve an invoice of this size (USD)."""
    if amount_cents < 500_000:
        return ROLE_ORDER[0]
    return ROLE_ORDER[1] if amount_cents < 5_000_000 else ROLE_ORDER[2]


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    def create(self) -> None:
        """Make a new, empty record. The caller removes any old file first."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path)
        try:
            conn.executescript(SCHEMA)
            conn.execute("INSERT INTO meta VALUES ('today', ?)", (str(TODAY),))
            conn.commit()
        finally:
            conn.close()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        if not self.path.exists():
            raise NorthleafError("The shared record is not loaded yet. Run: python lab.py load-history")
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()


def today(conn: sqlite3.Connection) -> int:
    return int(conn.execute("SELECT value FROM meta WHERE key = 'today'").fetchone()[0])


def next_number(conn: sqlite3.Connection, table: str, column: str, prefix: str) -> str:
    """The next ID in a series such as INV-0091 or APR-0134."""
    top = conn.execute(f"SELECT MAX(CAST(SUBSTR({column}, ?) AS INTEGER)) FROM {table}", (len(prefix) + 2,)).fetchone()[0]
    return f"{prefix}-{(top or 0) + 1:04d}"


def add_event(conn: sqlite3.Connection, kind: str, invoice_id: str | None, detail: str,
              agent: str, principal: str) -> int:
    cur = conn.execute(
        "INSERT INTO event (day, kind, invoice_id, detail, agent, principal) VALUES (?, ?, ?, ?, ?, ?)",
        (today(conn), kind, invoice_id, detail, agent, principal))
    return int(cur.lastrowid)
