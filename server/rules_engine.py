"""Routing rules engine: decides an invoice's queue from the rules in effect.

Money is whole cents everywhere. The rules are plain data, so this file stays
small and every check can recompute a queue the same way.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class RouteResult:
    queue: str
    rule_id: str
    reason: str


def dollars(cents: int) -> str:
    return f"${cents / 100:,.2f}"


def allowed_cents(tolerance: dict, po_cents: int) -> int:
    """Largest allowed gap between invoice and PO, in cents (rounded down)."""
    kind = tolerance["type"]
    if kind == "percent_of_po":
        return int(Decimal(po_cents) * Decimal(str(tolerance["percent"])) / 100)
    if kind == "flat_amount":
        return int(Decimal(str(tolerance["dollars"])) * 100)
    raise ValueError(f"Unknown tolerance type: {kind}")


def route(invoice: dict, po: dict | None, rules: dict, seen: set[tuple[str, str]]) -> RouteResult:
    """Apply the rules in order; the first rule that matches decides."""
    by_id = {rule["id"]: rule for rule in rules["rules"]}
    for rule_id in rules["order"]:
        rule = by_id[rule_id]
        reason = _match(rule, invoice, po, seen)
        if reason is not None:
            return RouteResult(rule["queue"], rule_id, reason)
    raise ValueError("No rule matched; the rules need a default rule.")


def _match(rule: dict, invoice: dict, po: dict | None, seen: set[tuple[str, str]]) -> str | None:
    kind, rule_id = rule["kind"], rule["id"]
    if kind == "duplicate":
        key = (invoice["vendor_id"], invoice["vendor_invoice_no"])
        return f"{rule_id}: invoice number already used by this vendor" if key in seen else None
    if kind == "missing_po":
        missing = not invoice.get("po_id") or po is None
        return f"{rule_id}: no purchase order reference" if missing else None
    if kind == "po_match":
        if po is None:
            return None
        gap = abs(invoice["amount_cents"] - po["amount_cents"])
        limit = allowed_cents(rule["tolerance"], po["amount_cents"])
        if gap > limit:
            return f"{rule_id}: amount differs from the PO by {dollars(gap)}; allowed {dollars(limit)}"
        return None
    if kind == "amount_threshold":
        limit = int(Decimal(str(rule["threshold_dollars"])) * 100)
        if invoice["amount_cents"] >= limit:
            return f"{rule_id}: amount is at or above {dollars(limit)}"
        return None
    if kind == "default":
        return f"{rule_id}: no other rule applied"
    raise ValueError(f"Unknown rule kind: {kind}")


def rules_at(versions: list[dict], base: dict, day: int) -> dict:
    """Rules in effect on a day: the newest version of each rule up to that day."""
    chosen: dict[str, tuple[int, dict]] = {}
    for version in versions:
        if version["day"] <= day and version["day"] >= chosen.get(version["rule_id"], (-1, {}))[0]:
            chosen[version["rule_id"]] = (version["day"], version["definition"])
    rules = [chosen[r["id"]][1] if r["id"] in chosen else r for r in base["rules"]]
    return {"order": base["order"], "rules": rules}
