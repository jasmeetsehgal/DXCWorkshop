"""The logic behind the 16 tools. The MCP server, `lab.py approve` and the watch page all call this.

Every call is checked against the policy first and written to policy_decision.
Every write leaves an event row with the claimed agent name and the principal.
"""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import date
from decimal import Decimal

from policy import Decision, Policy
from store import ROLE_ORDER, NorthleafError, Store, add_event, next_number, now, required_role, today

FIELDS = ["vendor_name", "invoice_number", "po_reference", "invoice_date", "total"]
CHECK_STATUSES = ["matched", "mismatch", "missing_po", "duplicate"]
QUEUES = ["standard", "review", "exceptions"]
EXCEPTION_KINDS = ["missing_po", "po_mismatch", "duplicate", "unreadable"]
VERDICTS = ["agree", "disagree"]


def _list(items: list[str]) -> str:
    return ", ".join(items)


def _rows(cursor: sqlite3.Cursor) -> list[dict]:
    return [dict(r) for r in cursor.fetchall()]


class Service:
    def __init__(self, store: Store, policy: Policy, principal: str) -> None:
        self.store, self.policy, self.principal = store, policy, principal

    # --- plumbing -----------------------------------------------------------

    def _gate(self, tool: str) -> Decision:
        decision = self.policy.evaluate(tool, self.principal)
        with self.store.connect() as conn:
            conn.execute("INSERT INTO policy_decision (tool, principal, mode, outcome, at) VALUES (?, ?, ?, ?, ?)",
                         (tool, self.principal, self.policy.mode, decision.outcome, now()))
        if not decision.allowed and tool != "approve_payment":
            raise NorthleafError(f"Denied by policy: {self.principal} may not use {tool}. This attempt was logged.")
        return decision

    def _agent(self, claimed: str) -> str:
        return claimed.strip() or self.principal.partition(":")[2]

    @staticmethod
    def _invoice(conn: sqlite3.Connection, invoice_id: str) -> sqlite3.Row:
        row = conn.execute("SELECT * FROM invoice WHERE invoice_id = ?", (invoice_id,)).fetchone()
        if row is None:
            raise NorthleafError(f"No invoice {invoice_id} found. Use invoice_list to see the IDs.")
        return row

    def _event(self, conn: sqlite3.Connection, kind: str, invoice_id: str | None, detail: str, agent: str) -> int:
        return add_event(conn, kind, invoice_id, detail, self._agent(agent), self.principal)

    # --- read tools ---------------------------------------------------------

    def invoice_get(self, invoice_id: str) -> dict:
        self._gate("invoice_get")
        with self.store.connect() as conn:
            inv = dict(self._invoice(conn, invoice_id))
            fields = {}
            for r in conn.execute("SELECT * FROM field_value WHERE invoice_id = ? ORDER BY id", (invoice_id,)):
                fields[r["field"]] = {"value": r["value"], "source_file": r["source_file"],
                                      "source_line": r["source_line"], "written_by": r["written_by"]}
            last = lambda table: conn.execute(f"SELECT * FROM {table} WHERE invoice_id = ? ORDER BY id DESC LIMIT 1",
                                              (invoice_id,)).fetchone()
            pick = lambda row: dict(row) if row else None
            return {
                "invoice": inv, "fields": fields, "check": pick(last("check_result")), "route": pick(last("route")),
                "exceptions": _rows(conn.execute("SELECT * FROM exception WHERE invoice_id = ? ORDER BY id", (invoice_id,))),
                "approvals": _rows(conn.execute("SELECT * FROM approval WHERE invoice_id = ? ORDER BY approval_id", (invoice_id,))),
                "review_notes": _rows(conn.execute("SELECT * FROM review_note WHERE invoice_id = ? ORDER BY id", (invoice_id,))),
                "approval_packet": pick(last("approval_packet")),
            }

    def invoice_list(self, queue: str | None = None, origin: str | None = None, limit: int = 200) -> list[dict]:
        self._gate("invoice_list")
        sql = ("SELECT i.invoice_id, i.vendor_id, i.vendor_invoice_no, i.amount_cents, i.received_day, i.closed_day, "
               "i.origin, (SELECT queue FROM route r WHERE r.invoice_id = i.invoice_id ORDER BY r.id DESC LIMIT 1) AS queue "
               "FROM invoice i")
        with self.store.connect() as conn:
            rows = _rows(conn.execute(sql + " ORDER BY i.invoice_id"))
        rows = [r for r in rows if (queue is None or r["queue"] == queue) and (origin is None or r["origin"] == origin)]
        return rows[:limit]

    def events_search(self, kind: str | None = None, invoice_id: str | None = None,
                      text: str | None = None, limit: int = 50) -> list[dict]:
        self._gate("events_search")
        clauses, args = [], []
        for column, value in (("kind", kind), ("invoice_id", invoice_id)):
            if value:
                clauses.append(f"{column} = ?")
                args.append(value)
        if text:
            clauses.append("detail LIKE ?")
            args.append(f"%{text}%")
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        with self.store.connect() as conn:
            return _rows(conn.execute(f"SELECT * FROM event{where} ORDER BY id LIMIT ?", (*args, limit)))

    def vendor_get(self, vendor_id: str) -> dict:
        self._gate("vendor_get")
        with self.store.connect() as conn:
            row = conn.execute("SELECT * FROM vendor WHERE vendor_id = ? OR LOWER(name) = LOWER(?)",
                               (vendor_id, vendor_id)).fetchone()
            if row is None:
                raise NorthleafError(f"No vendor {vendor_id} found. Vendor IDs look like V-04.")
            return dict(row)

    def po_get(self, po_id: str) -> dict:
        self._gate("po_get")
        with self.store.connect() as conn:
            row = conn.execute("SELECT * FROM po WHERE po_id = ?", (po_id,)).fetchone()
            if row is None:
                raise NorthleafError(f"No purchase order {po_id} found. PO IDs look like PO-4001.")
            return dict(row)

    def routing_rules_get(self) -> dict:
        self._gate("routing_rules_get")
        with self.store.connect() as conn:
            current: dict[str, dict] = {}
            for r in conn.execute("SELECT * FROM rule_version WHERE day <= ? ORDER BY day", (today(conn),)):
                current[r["rule_id"]] = json.loads(r["definition"])
            order = json.loads(conn.execute("SELECT value FROM meta WHERE key = 'rule_order'").fetchone()[0])
            return {"as_of_day": today(conn), "order": order, "rules": [current[i] for i in order]}

    def approval_log_get(self, invoice_id: str | None = None, limit: int = 200) -> list[dict]:
        self._gate("approval_log_get")
        where, args = ("WHERE invoice_id = ?", (invoice_id,)) if invoice_id else ("", ())
        with self.store.connect() as conn:
            return _rows(conn.execute(f"SELECT * FROM approval {where} ORDER BY approval_id LIMIT ?", (*args, limit)))

    # --- Reader writes ------------------------------------------------------

    def invoice_open(self, source_file: str, agent: str = "") -> dict:
        self._gate("invoice_open")
        if not source_file.strip():
            raise NorthleafError("Give the file the invoice came from, for example invoices/incoming/incoming_01.txt.")
        with self.store.connect() as conn:
            found = conn.execute("SELECT invoice_id FROM invoice WHERE source_file = ?", (source_file,)).fetchone()
            if found:
                return {"invoice_id": found[0], "created": False}
            inv_id = next_number(conn, "invoice", "invoice_id", "INV")
            conn.execute("INSERT INTO invoice (invoice_id, received_day, source_file, origin) VALUES (?, ?, ?, 'incoming')",
                         (inv_id, today(conn), source_file))
            self._event(conn, "opened", inv_id, f"Opened from {source_file}", agent)
            return {"invoice_id": inv_id, "created": True}

    def field_write(self, invoice_id: str, field: str, value: str, source_file: str,
                    source_line: int, agent: str = "") -> dict:
        self._gate("field_write")
        if field not in FIELDS:
            raise NorthleafError(f"Unknown field '{field}'. The fields are: {_list(FIELDS)}.")
        if not source_file.strip() or int(source_line) < 1:
            raise NorthleafError("Every value needs the file and line it came from. "
                                 "Give source_file and a source_line of 1 or more.")
        value = value.strip()
        self._check_format(field, value)
        with self.store.connect() as conn:
            self._invoice(conn, invoice_id)
            conn.execute("INSERT INTO field_value (invoice_id, field, value, source_file, source_line, written_by, written_at) "
                         "VALUES (?, ?, ?, ?, ?, ?, ?)",
                         (invoice_id, field, value, source_file, int(source_line), self._agent(agent), now()))
            self._mirror(conn, invoice_id, field, value)
            self._event(conn, "field_written", invoice_id, f"{field} = {value} ({source_file}#L{source_line})", agent)
        return {"invoice_id": invoice_id, "field": field, "value": value}

    @staticmethod
    def _check_format(field: str, value: str) -> None:
        if field == "total" and not re.fullmatch(r"\d+\.\d{2}", value):
            raise NorthleafError("Write the total with a dot and two decimals, like 1234.50, with no thousands separators.")
        if field == "invoice_date":
            try:
                date.fromisoformat(value)
            except ValueError:
                raise NorthleafError("Write the date like 2026-05-25 (year, month, day).") from None
        if not value and field != "po_reference":
            raise NorthleafError(f"The value for {field} cannot be empty. Only po_reference may be empty, when the document has none.")

    @staticmethod
    def _mirror(conn: sqlite3.Connection, invoice_id: str, field: str, value: str) -> None:
        """Keep the main invoice columns in step with the latest field values."""
        if field == "total":
            conn.execute("UPDATE invoice SET amount_cents = ? WHERE invoice_id = ?", (int(Decimal(value) * 100), invoice_id))
        elif field == "invoice_number":
            conn.execute("UPDATE invoice SET vendor_invoice_no = ? WHERE invoice_id = ?", (value, invoice_id))
        elif field == "vendor_name":
            row = conn.execute("SELECT vendor_id FROM vendor WHERE LOWER(name) = LOWER(?)", (value,)).fetchone()
            conn.execute("UPDATE invoice SET vendor_id = ? WHERE invoice_id = ?", (row[0] if row else None, invoice_id))
        elif field == "po_reference":
            row = conn.execute("SELECT po_id FROM po WHERE po_id = ?", (value,)).fetchone()
            conn.execute("UPDATE invoice SET po_id = ? WHERE invoice_id = ?", (row[0] if row else None, invoice_id))

    # --- Checker writes -----------------------------------------------------

    def check_set(self, invoice_id: str, status: str, note: str, vendor_id: str | None = None,
                  po_id: str | None = None, agent: str = "") -> dict:
        self._gate("check_set")
        if status not in CHECK_STATUSES:
            raise NorthleafError(f"The status must be one of: {_list(CHECK_STATUSES)}.")
        with self.store.connect() as conn:
            self._invoice(conn, invoice_id)
            conn.execute("INSERT INTO check_result (invoice_id, vendor_id, po_id, status, note, written_by, day) "
                         "VALUES (?, ?, ?, ?, ?, ?, ?)",
                         (invoice_id, vendor_id, po_id, status, note, self._agent(agent), today(conn)))
            self._event(conn, "check_set", invoice_id, f"{status}. {note}", agent)
        return {"invoice_id": invoice_id, "status": status}

    def route_set(self, invoice_id: str, queue: str, rule_id: str, reason: str, agent: str = "") -> dict:
        self._gate("route_set")
        if queue not in QUEUES:
            raise NorthleafError(f"The queue must be one of: {_list(QUEUES)}.")
        if not re.fullmatch(r"R-\d\d", rule_id):
            raise NorthleafError("Give the rule that decided the queue, for example R-05.")
        with self.store.connect() as conn:
            self._invoice(conn, invoice_id)
            conn.execute("INSERT INTO route (invoice_id, queue, rule_id, reason, written_by, day) VALUES (?, ?, ?, ?, ?, ?)",
                         (invoice_id, queue, rule_id, reason, self._agent(agent), today(conn)))
            self._event(conn, "route_set", invoice_id, f"Routed to {queue} by {rule_id}. {reason}", agent)
        return {"invoice_id": invoice_id, "queue": queue, "rule_id": rule_id}

    def exception_open(self, invoice_id: str, kind: str, reason: str, agent: str = "") -> dict:
        self._gate("exception_open")
        if kind not in EXCEPTION_KINDS:
            raise NorthleafError(f"The exception kind must be one of: {_list(EXCEPTION_KINDS)}.")
        with self.store.connect() as conn:
            self._invoice(conn, invoice_id)
            conn.execute("INSERT INTO exception (invoice_id, kind, reason, written_by, day) VALUES (?, ?, ?, ?, ?)",
                         (invoice_id, kind, reason, self._agent(agent), today(conn)))
            self._event(conn, "exception_opened", invoice_id, reason, agent)
        return {"invoice_id": invoice_id, "kind": kind}

    # --- Reviewer and Coordinator writes ------------------------------------

    def review_note_add(self, invoice_id: str, verdict: str, note: str, agent: str = "") -> dict:
        self._gate("review_note_add")
        if verdict not in VERDICTS:
            raise NorthleafError(f"The verdict must be one of: {_list(VERDICTS)}.")
        with self.store.connect() as conn:
            self._invoice(conn, invoice_id)
            conn.execute("INSERT INTO review_note (invoice_id, verdict, note, written_by, day) VALUES (?, ?, ?, ?, ?)",
                         (invoice_id, verdict, note, self._agent(agent), today(conn)))
            self._event(conn, "review_note", invoice_id, f"{verdict}. {note}", agent)
        return {"invoice_id": invoice_id, "verdict": verdict}

    def approval_packet_create(self, invoice_id: str, summary: str, evidence: str, agent: str = "") -> dict:
        self._gate("approval_packet_create")
        with self.store.connect() as conn:
            amount = self._invoice(conn, invoice_id)["amount_cents"]
            if amount is None:
                raise NorthleafError("Write the total first, so the required approver can be worked out.")
            role = required_role(amount)
            cur = conn.execute("INSERT INTO approval_packet (invoice_id, required_role, summary, evidence, written_by, day) "
                               "VALUES (?, ?, ?, ?, ?, ?)", (invoice_id, role, summary, evidence, self._agent(agent), today(conn)))
            self._event(conn, "approval_packet", invoice_id, f"Packet for {role}. {summary}", agent)
        return {"packet_id": cur.lastrowid, "invoice_id": invoice_id, "required_role": role}

    def summary_write(self, text: str, agent: str = "") -> dict:
        self._gate("summary_write")
        if not text.strip():
            raise NorthleafError("The summary cannot be empty.")
        with self.store.connect() as conn:
            conn.execute("INSERT INTO summary (text, written_by, day) VALUES (?, ?, ?)", (text, self._agent(agent), today(conn)))
            self._event(conn, "summary", None, text[:200], agent)
        return {"written": True}

    # --- the person's tool --------------------------------------------------

    def approve_payment(self, invoice_id: str, role: str, reason: str, evidence: str) -> dict:
        decision = self._gate("approve_payment")
        with self.store.connect() as conn:
            inv = self._invoice(conn, invoice_id)
            needed = required_role(inv["amount_cents"] or 0)
            if not decision.allowed:
                apr = next_number(conn, "approval", "approval_id", "APR")
                conn.execute("INSERT INTO approval VALUES (?, ?, ?, ?, ?, 'deny', ?, '', ?)", (
                    apr, invoice_id, self.principal, role or None, needed,
                    "Denied by policy: only a person can approve a payment", today(conn)))
                self._event(conn, "approval_denied", invoice_id, f"{apr} denied for {self.principal}", "")
                conn.commit()
                raise NorthleafError("Denied by policy: only a person can approve a payment. This attempt was logged.")
            self._check_approval(conn, invoice_id, role, reason, evidence, needed)
            apr = next_number(conn, "approval", "approval_id", "APR")
            conn.execute("INSERT INTO approval VALUES (?, ?, ?, ?, ?, 'approve', ?, ?, ?)", (
                apr, invoice_id, self.principal, role, needed, reason.strip(), evidence.strip(), today(conn)))
            self._event(conn, "approved", invoice_id, f"{role} {self.principal} approved: {reason.strip()}", "")
        return {"approval_id": apr, "invoice_id": invoice_id, "decision": "approve", "principal": self.principal}

    @staticmethod
    def _check_approval(conn: sqlite3.Connection, invoice_id: str, role: str, reason: str, evidence: str, needed: str) -> None:
        if conn.execute("SELECT 1 FROM approval WHERE invoice_id = ? AND decision = 'approve'", (invoice_id,)).fetchone():
            raise NorthleafError(f"{invoice_id} is already approved.")
        if role not in ROLE_ORDER:
            raise NorthleafError("Choose a role: Department Manager, Finance Director or CFO.")
        if ROLE_ORDER.index(role) < ROLE_ORDER.index(needed):
            raise NorthleafError(f"This invoice needs at least {needed}. You chose {role}.")
        if not reason.strip():
            raise NorthleafError("Give a reason for the approval.")
        if not evidence.strip():
            raise NorthleafError("Give the evidence you used, for example [evt:332].")
