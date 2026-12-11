"""python lab.py approve INV-xxxx: a person approves one invoice.

It needs a real terminal and a typed confirmation, so an agent in a Claude Code session cannot run it.
The approval is recorded as human:<user> through the same server code the tools use.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Callable

_SERVER = Path(__file__).resolve().parent / "server"
if _SERVER.is_dir() and str(_SERVER) not in sys.path:
    sys.path.insert(0, str(_SERVER))
import policy as policy_module  # noqa: E402
import store as store_module  # noqa: E402
from service import Service  # noqa: E402


def person_name(user: str) -> str:
    return re.sub(r"\s+", ".", user.strip()) or "unknown"


def record_approval(root: Path, invoice_id: str, user: str, role: str, reason: str, evidence: str) -> dict:
    """Write the approval as a person. Raises NorthleafError (a plain sentence) or PolicyError."""
    policy = policy_module.load_policy(root / "policy" / "approval.rules.json")
    service = Service(store_module.Store(root / ".lab" / "record.db"), policy, f"human:{person_name(user)}")
    return service.approve_payment(invoice_id, role, reason, evidence)


def _choose_role(answer: str) -> str | None:
    roles = store_module.ROLE_ORDER
    answer = answer.strip()
    if answer.isdigit() and 1 <= int(answer) <= len(roles):
        return roles[int(answer) - 1]
    return next((r for r in roles if r.lower() == answer.lower()), None)


def approve_flow(root: Path, invoice_id: str, ask: Callable[[str], str], say: Callable[[str], None],
                 has_terminal: bool, user: str) -> int:
    invoice_id = invoice_id.strip().upper()
    if not has_terminal:
        say("This command needs a real terminal window, because only a person may approve a payment. "
            f"Open a terminal yourself and run: python lab.py approve {invoice_id}")
        return 2
    db = root / ".lab" / "record.db"
    if not db.is_file():
        say("The shared record is not loaded yet. Run: python lab.py load-history")
        return 1
    with store_module.Store(db).connect() as conn:
        inv = conn.execute("SELECT i.amount_cents, v.name FROM invoice i LEFT JOIN vendor v ON v.vendor_id = i.vendor_id "
                           "WHERE i.invoice_id = ?", (invoice_id,)).fetchone()
        done = conn.execute("SELECT approval_id FROM approval WHERE invoice_id = ? AND decision = 'approve'",
                            (invoice_id,)).fetchone()
        queue = conn.execute("SELECT queue FROM route WHERE invoice_id = ? ORDER BY id DESC LIMIT 1", (invoice_id,)).fetchone()
        latest = conn.execute("SELECT MAX(id) FROM event WHERE invoice_id = ?", (invoice_id,)).fetchone()[0]
    if inv is None:
        say(f"There is no invoice {invoice_id} in the shared record.")
        return 1
    if done:
        say(f"{invoice_id} is already approved ({done[0]}).")
        return 1
    if inv["amount_cents"] is None:
        say(f"{invoice_id} has no amount yet, so nobody can approve it. Let the Reader finish it first.")
        return 1
    needed = store_module.required_role(inv["amount_cents"])
    say(f"Invoice {invoice_id} from {inv['name'] or 'an unknown vendor'}: ${inv['amount_cents'] / 100:,.2f}")
    say(f"Queue: {queue[0] if queue else 'not routed yet'}. This invoice needs at least: {needed}.")
    try:
        policy_module.load_policy(root / "policy" / "approval.rules.json")
    except policy_module.PolicyError as exc:
        say(str(exc))
        return 1
    roles = store_module.ROLE_ORDER
    say("")
    say("You play one of these roles: " + ", ".join(f"{n} {r}" for n, r in enumerate(roles, 1)))
    role = _choose_role(ask("Type a number or the role name: "))
    if role is None:
        say("That is not one of the roles. Nothing was approved.")
        return 1
    if roles.index(role) < roles.index(needed):
        say(f"This invoice needs at least {needed}. You chose {role}. Nothing was approved.")
        return 1
    reason = ask("Reason for approving: ").strip()
    if not reason:
        say("A reason is required. Nothing was approved.")
        return 1
    default = f"[evt:{latest}]" if latest else ""
    evidence = ask(f"Evidence (press Enter for {default}): " if default else "Evidence, for example [evt:332]: ").strip() or default
    if ask(f"To approve, type the invoice ID ({invoice_id}): ").strip() != invoice_id:
        say("The ID did not match. Nothing was approved.")
        return 1
    try:
        result = record_approval(root, invoice_id, user, role, reason, evidence)
    except (store_module.NorthleafError, policy_module.PolicyError) as exc:
        say(str(exc))
        return 1
    say(f"Approved. {result['approval_id']} is recorded as {result['principal']} ({role}).")
    return 0
