---
name: check-and-route
description: How to check one Northleaf invoice against its vendor and PO and route it to a queue with the routing rules. Use it for every invoice after the Reader has written its fields.
---

# Check and route an invoice

1. Get the invoice with invoice_get. Note its vendor, vendor invoice number, PO and total.
2. Match the vendor with vendor_get, and the PO with po_get. Note the PO amount.
3. Look for a duplicate: another invoice from the same vendor with the same vendor invoice number (invoice_list).
4. Apply the rules in [routing-table.md](routing-table.md) in the order listed. The first rule that matches decides. Confirm the rules with routing_rules_get, which is always the latest.
5. Record the check with check_set: matched, mismatch, missing_po or duplicate.
6. Set the queue with route_set, with the rule ID and one line of reason.
7. If the queue is exceptions, open an exception with exception_open: duplicate, missing_po or po_mismatch.

## When something is unclear

- No PO reference, or a PO that does not exist: rule R-02 applies.
- If the total is missing, do not route. Open an exception of kind unreadable and say which field is missing.
- Never change a field. If a value looks wrong, say so in the reason and leave it to the Reader.

## What to send back

The invoice ID, the check status, the queue, the rule ID and one line of reason.
