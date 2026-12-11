"""load-history: merge the four silos into one shared record.

The silos each hold a partial view with their own ID style. The crosswalk in
data/ is the only thing that links them. Routes and exception reasons are
worked out again with the rules in effect on each invoice's day.
"""

from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

import rules_engine as eng
from store import Store, required_role

EXCEPTION_KIND = {"R-02": "missing_po", "R-03": "po_mismatch", "R-04": "duplicate"}
CHECK_STATUS = {"R-02": "missing_po", "R-03": "mismatch", "R-04": "duplicate"}
EVENT_ORDER = {"rule_changed": 0, "received": 1, "routed": 2, "exception_opened": 3, "approved": 4, "paid": 5}
APPROVAL_LINE = re.compile(
    r"^(\d{4}-\d\d-\d\d) (APR-\d{4}) actor=(\S+) role=(.+?) decision=(\w+) reason=(.+)$")


class LoadError(Exception):
    """A problem loading the history, written as a plain sentence."""


@dataclass(frozen=True)
class LoadReport:
    before: dict
    after: dict

    def text(self) -> str:
        b, a = self.before, self.after
        total = b["planning"] + b["support"] + b["operations"] + b["security"]
        return "\n".join([
            "Before: 4 ID systems, 4 separate copies of the data",
            f"  Planning   (aging files)    {b['planning']:>4} invoice IDs",
            f"  Support    (vendor emails)  {b['support']:>4} vendor invoice numbers",
            f"  Operations (queues)         {b['operations']:>4} queue IDs",
            f"  Security   (approval logs)  {b['security']:>4} approval IDs",
            f"  Total                       {total:>4} IDs that do not match each other",
            "After: 1 ID system, 1 shared record",
            f"  {a['invoices']} invoices, each one carrying its vendor number, queue ID and approval ID",
            f"  {a['events']} events, {a['approvals']} approvals, {a['routes']} routes, {a['exceptions']} exceptions",
        ])


def _read_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def _read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _cents(amount: str) -> int:
    return int(Decimal(amount) * 100)


def _count_before(pkg: Path) -> dict:
    silos = pkg / "silos"
    planning = {r["invoice_id"] for p in sorted((silos / "planning").glob("aging_week_*.csv")) for r in _read_csv(p)}
    mail = (silos / "support" / "vendor_emails.jsonl").read_text(encoding="utf-8")
    ops = {r["queue_item_id"] for r in _read_csv(silos / "operations" / "queue_snapshot.csv")}
    sec = set(re.findall(r"APR-\d{4}", (silos / "security" / "approvals.log").read_text(encoding="utf-8")))
    return {"planning": len(planning), "support": len(set(re.findall(r"[A-Z]{3}-2026-\d{4}", mail))),
            "operations": len(ops), "security": len(sec)}


def _invoices(pkg: Path, day_of) -> list[dict]:
    names = {v["name"]: v["vendor_id"] for v in _read_json(pkg / "data" / "vendors.json")}
    cross = {r["invoice_id"]: r for r in _read_csv(pkg / "data" / "crosswalk.csv")}
    seen: dict[str, dict] = {}
    for path in sorted((pkg / "silos" / "planning").glob("aging_week_*.csv")):
        for row in _read_csv(path):
            item = seen.setdefault(row["invoice_id"], {"first": row})
            item["last_days_open"] = int(row["days_open"])
    invoices = []
    for inv_id, item in sorted(seen.items()):
        link, first = cross[inv_id], item["first"]
        received = day_of(first["received"])
        open_now = bool(link["queue_item_id"])
        invoices.append({
            "invoice_id": inv_id, "vendor_id": names[first["vendor"]], "vendor_name": first["vendor"],
            "vendor_invoice_no": link["vendor_invoice_no"], "po_id": link["po_id"] or None,
            "amount_cents": _cents(first["amount"]), "received_day": received,
            "closed_day": None if open_now else received + item["last_days_open"],
            "queue_item_id": link["queue_item_id"] or None, "approval_id": link["approval_id"] or None})
    return invoices


def load_history(package_root: Path, db_path: Path) -> LoadReport:
    pkg = Path(package_root)
    if not (pkg / "data").is_dir() or not (pkg / "silos").is_dir():
        raise LoadError(f"Cannot find the data and silos folders in {pkg}. Run: python lab.py setup")
    calendar = _read_json(pkg / "data" / "calendar.json")
    day1 = date.fromisoformat(calendar["day1"])

    def day_of(iso: str) -> int:
        return (date.fromisoformat(iso) - day1).days + 1

    versions = _read_json(pkg / "data" / "rule_versions.json")
    base = _read_json(pkg / "silos" / "operations" / "routing_rules_current.json")
    pos = _read_json(pkg / "data" / "purchase_orders.json")
    invoices = _invoices(pkg, day_of)
    by_po = {p["po_id"]: p for p in pos}

    path = Path(db_path)
    path.unlink(missing_ok=True)
    store = Store(path)
    store.create()
    with store.connect() as conn:
        conn.execute("INSERT INTO meta VALUES ('rule_order', ?)", (json.dumps(base["order"]),))
        for v in _read_json(pkg / "data" / "vendors.json"):
            conn.execute("INSERT INTO vendor VALUES (?, ?, ?, ?, ?)",
                         (v["vendor_id"], v["name"], v["invoice_prefix"], v["currency"], v["payment_terms_days"]))
        for p in sorted(pos, key=lambda x: x["po_id"]):
            conn.execute("INSERT INTO po VALUES (?, ?, ?, ?)", (p["po_id"], p["vendor_id"], p["amount_cents"], p["issued"]))
        for v in versions:
            conn.execute("INSERT INTO rule_version VALUES (?, ?, ?)",
                         (v["rule_id"], v["day"], json.dumps(v["definition"], sort_keys=True)))
        for i in invoices:
            conn.execute("INSERT INTO invoice VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'history')", (
                i["invoice_id"], i["vendor_id"], i["vendor_invoice_no"], i["po_id"], i["amount_cents"],
                i["received_day"], i["closed_day"], None, i["queue_item_id"]))

        events = _route_all(conn, invoices, versions, base, by_po)
        events += _rule_events(versions)
        events += _paid_events(invoices)
        approvals = _read_approvals(pkg, invoices, day_of)
        events += [(a["day"], EVENT_ORDER["approved"], a["invoice_id"], "approved",
                    f"{a['role']} {a['actor']} approved: {a['reason']}") for a in approvals]
        ids = _insert_events(conn, events, invoices)
        _insert_approvals(conn, approvals, ids)
        counts = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                  for t in ("invoice", "event", "approval", "route", "exception")}
    after = {"invoices": counts["invoice"], "events": counts["event"], "approvals": counts["approval"],
             "routes": counts["route"], "exceptions": counts["exception"]}
    return LoadReport(_count_before(pkg), after)


def _route_all(conn, invoices: list[dict], versions: list[dict], base: dict, pos: dict) -> list[tuple]:
    events: list[tuple] = []
    seen: set[tuple[str, str]] = set()
    for inv in sorted(invoices, key=lambda i: (i["received_day"], i["invoice_id"])):
        day = inv["received_day"]
        res = eng.route({**inv}, pos.get(inv["po_id"]), eng.rules_at(versions, base, day), seen)
        seen.add((inv["vendor_id"], inv["vendor_invoice_no"]))
        conn.execute("INSERT INTO route (invoice_id, queue, rule_id, reason, written_by, day) VALUES (?, ?, ?, ?, 'history', ?)",
                     (inv["invoice_id"], res.queue, res.rule_id, res.reason, day))
        conn.execute("INSERT INTO check_result (invoice_id, vendor_id, po_id, status, note, written_by, day) "
                     "VALUES (?, ?, ?, ?, ?, 'history', ?)",
                     (inv["invoice_id"], inv["vendor_id"], inv["po_id"],
                      CHECK_STATUS.get(res.rule_id, "matched"), res.reason, day))
        events.append((day, EVENT_ORDER["received"], inv["invoice_id"], "received",
                       f"Invoice {inv['vendor_invoice_no']} from {inv['vendor_name']} for ${inv['amount_cents'] / 100:,.2f}"))
        events.append((day, EVENT_ORDER["routed"], inv["invoice_id"], "routed", f"Routed to {res.queue}. {res.reason}"))
        if res.queue == "exceptions":
            conn.execute("INSERT INTO exception (invoice_id, kind, reason, written_by, day) VALUES (?, ?, ?, 'history', ?)",
                         (inv["invoice_id"], EXCEPTION_KIND[res.rule_id], res.reason, day))
            events.append((day, EVENT_ORDER["exception_opened"], inv["invoice_id"], "exception_opened", res.reason))
    return events


def _rule_events(versions: list[dict]) -> list[tuple]:
    events, count = [], {}
    for v in sorted(versions, key=lambda v: (v["day"], v["rule_id"])):
        count[v["rule_id"]] = count.get(v["rule_id"], 0) + 1
        if v["day"] > 1:
            events.append((v["day"], EVENT_ORDER["rule_changed"], None, "rule_changed",
                           f"Rule {v['rule_id']} updated to version {count[v['rule_id']]}"))
    return events


def _paid_events(invoices: list[dict]) -> list[tuple]:
    return [(i["closed_day"], EVENT_ORDER["paid"], i["invoice_id"], "paid", "Payment released")
            for i in invoices if i["closed_day"] is not None]


def _read_approvals(pkg: Path, invoices: list[dict], day_of) -> list[dict]:
    by_apr = {i["approval_id"]: i for i in invoices if i["approval_id"]}
    out = []
    for line in (pkg / "silos" / "security" / "approvals.log").read_text(encoding="utf-8").splitlines():
        m = APPROVAL_LINE.match(line)
        if not m:
            raise LoadError(f"A line in approvals.log is not in the expected form: {line[:60]}")
        iso, apr, actor, role, decision, reason = m.groups()
        inv = by_apr.get(apr)
        if inv is None:
            raise LoadError(f"{apr} in approvals.log has no invoice in the crosswalk.")
        out.append({"approval_id": apr, "invoice_id": inv["invoice_id"], "actor": actor, "role": role,
                    "decision": decision, "reason": reason, "day": day_of(iso), "amount_cents": inv["amount_cents"]})
    return out


def _insert_events(conn, events: list[tuple], invoices: list[dict]) -> dict[tuple[str, str], int]:
    ids: dict[tuple[str, str], int] = {}
    for n, (day, _, inv_id, kind, detail) in enumerate(sorted(events, key=lambda e: (e[0], e[1], e[2] or "")), 1):
        conn.execute("INSERT INTO event (id, day, kind, invoice_id, detail, agent, principal) VALUES (?, ?, ?, ?, ?, 'history', 'system')",
                     (n, day, kind, inv_id, detail))
        ids[(inv_id or "", kind)] = n
    return ids


def _insert_approvals(conn, approvals: list[dict], ids: dict[tuple[str, str], int]) -> None:
    for a in approvals:
        point = ids.get((a["invoice_id"], "exception_opened")) or ids[(a["invoice_id"], "routed")]
        conn.execute("INSERT INTO approval VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (
            a["approval_id"], a["invoice_id"], a["actor"], a["role"], required_role(a["amount_cents"]),
            a["decision"], a["reason"], f"[evt:{point}]", a["day"]))
