---
name: check-and-route
description: How to check one Northleaf invoice that the Reader has recorded, apply the routing table in order, set its queue and open an exception when one applies. Use when you are asked to check or route an invoice.
---

# Check and route one invoice

1. Read the invoice with invoice_get. Confirm the vendor, the PO reference, the invoice date and the total are all there.
2. Match the invoice to its vendor and its PO. Record the result with check_set.
3. Read the routing table in [routing-table.md](routing-table.md). Apply the rules in the order it lists. The first rule that matches decides the queue.
4. Set the queue with route_set, and name the rule that decided it.
5. If the rule sends the invoice to exceptions, open an exception with exception_open, with the rule ID and the evidence pointers.
6. Check that every invoice you handled has one check and one queue.

## When something is unclear

- If the PO reference is missing, apply R-02 as written. Do not invent a PO.
- If the vendor or PO does not match any record, stop and say which one you could not find.
- If the routing table does not list a rule you need, stop and report it. Do not make one up.

## What to send back

The invoice ID, the queue it went to, and the rule that decided it. Add the exception ID if you opened one.
