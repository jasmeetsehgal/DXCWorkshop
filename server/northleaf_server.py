"""The northleaf MCP server: the shared record's 16 tools over stdio.

Standard output belongs to the protocol, so nothing here may write to it.
Messages go to the log on standard error. The policy file and the record are
read on every call, so changing the policy takes effect with no restart.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from policy import load_policy, principal_from_env
from service import Service
from store import Store

logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="northleaf: %(message)s")
HERE = Path(__file__).resolve().parent
mcp = FastMCP("northleaf")


def _service() -> Service:
    root = HERE.parent
    db = Path(os.environ.get("NORTHLEAF_DB") or root / ".lab" / "record.db")
    policy = Path(os.environ.get("NORTHLEAF_POLICY") or root / "policy" / "approval.rules.json")
    return Service(Store(db), load_policy(policy), principal_from_env(os.environ))


# Read tools: any agent.

@mcp.tool()
def invoice_get(invoice_id: str) -> dict:
    """Get one invoice with its fields, check, route, exceptions, approvals and notes."""
    return _service().invoice_get(invoice_id)


@mcp.tool()
def invoice_list(queue: str | None = None, origin: str | None = None, limit: int = 200) -> list[dict]:
    """List invoices. Filter by queue (standard, review, exceptions) or origin (history, incoming)."""
    return _service().invoice_list(queue, origin, limit)


@mcp.tool()
def events_search(kind: str | None = None, invoice_id: str | None = None, text: str | None = None,
                  limit: int = 50) -> list[dict]:
    """Search the event history by kind, invoice or words in the detail."""
    return _service().events_search(kind, invoice_id, text, limit)


@mcp.tool()
def vendor_get(vendor_id: str) -> dict:
    """Get a vendor by ID (like V-04) or by name."""
    return _service().vendor_get(vendor_id)


@mcp.tool()
def po_get(po_id: str) -> dict:
    """Get a purchase order by ID (like PO-4001)."""
    return _service().po_get(po_id)


@mcp.tool()
def routing_rules_get() -> dict:
    """Get the routing rules in effect today, in the order they are applied."""
    return _service().routing_rules_get()


@mcp.tool()
def approval_log_get(invoice_id: str | None = None, limit: int = 200) -> list[dict]:
    """Get the approval log: who approved or was denied, in what role, why, and on what evidence."""
    return _service().approval_log_get(invoice_id, limit)


# Reader writes.

@mcp.tool()
def invoice_open(source_file: str, agent: str = "reader") -> dict:
    """Open a new invoice record for an incoming document. Safe to repeat for the same file."""
    return _service().invoice_open(source_file, agent)


@mcp.tool()
def field_write(invoice_id: str, field: str, value: str, source_file: str, source_line: int,
                agent: str = "reader") -> dict:
    """Write one field with the file and line it came from. Fields: vendor_name, invoice_number,
    po_reference, invoice_date (like 2026-05-25), total (like 1234.50)."""
    return _service().field_write(invoice_id, field, value, source_file, source_line, agent)


# Checker writes.

@mcp.tool()
def check_set(invoice_id: str, status: str, note: str, vendor_id: str | None = None,
              po_id: str | None = None, agent: str = "checker") -> dict:
    """Record the check result: matched, mismatch, missing_po or duplicate."""
    return _service().check_set(invoice_id, status, note, vendor_id, po_id, agent)


@mcp.tool()
def route_set(invoice_id: str, queue: str, rule_id: str, reason: str, agent: str = "checker") -> dict:
    """Set the queue (standard, review or exceptions) and the rule that decided it."""
    return _service().route_set(invoice_id, queue, rule_id, reason, agent)


@mcp.tool()
def exception_open(invoice_id: str, kind: str, reason: str, agent: str = "checker") -> dict:
    """Open an exception: missing_po, po_mismatch, duplicate or unreadable."""
    return _service().exception_open(invoice_id, kind, reason, agent)


# Reviewer writes.

@mcp.tool()
def review_note_add(invoice_id: str, verdict: str, note: str, agent: str = "reviewer") -> dict:
    """Add a review note: agree or disagree with the reading and routing."""
    return _service().review_note_add(invoice_id, verdict, note, agent)


@mcp.tool()
def approval_packet_create(invoice_id: str, summary: str, evidence: str, agent: str = "reviewer") -> dict:
    """Prepare the packet a person needs to decide: the summary, the evidence and the required role."""
    return _service().approval_packet_create(invoice_id, summary, evidence, agent)


# Coordinator writes.

@mcp.tool()
def summary_write(text: str, agent: str = "coordinator") -> dict:
    """Write the batch summary."""
    return _service().summary_write(text, agent)


# The person's tool. Agents can try it and are denied.

@mcp.tool()
def approve_payment(invoice_id: str, role: str, reason: str, evidence: str) -> dict:
    """Approve a payment. Only a person may do this. Needs a role (Department Manager, Finance Director or CFO),
    a reason and the evidence used."""
    return _service().approve_payment(invoice_id, role, reason, evidence)


if __name__ == "__main__":
    mcp.run()
