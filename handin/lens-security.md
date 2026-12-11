# Hand-in (Security lens)

Question: Who approved what, and why?

## Facts

- INV-0002 was approved by a Department Manager on day 8, as an exception cleared, under APR-0101 [appr:APR-0101] [evt:25].
- The exception on INV-0002 was an R-03 amount gap of $133.37 against an allowed $27.00 [evt:7].
- INV-0002 was paid on day 9 [evt:29].
- INV-0095 carries vendor invoice number BRI-2026-1022, the same number as INV-0002 [inv:INV-0095.invoice_number] [evt:405].
- The Checker first routed INV-0095 to standard under R-05, and it was re-routed to exceptions under R-04 [evt:401] [evt:404] [trace:248].
- The check note on INV-0095 still says "No duplicate shown" [evt:400].
- The Reviewer marked INV-0095 as not ready, because APR-0101 does not cover it [evt:429] [trace:373].
- The R-03 tolerance changed on day 47 from 1 percent of the PO to a flat $1.00 [evt:163] [file:silos/security/admin_changes.log#L6].
- Exception clearances in the approval log: 3 before day 47 and 9 on or after it [file:silos/security/approvals.log#L2] [file:silos/security/approvals.log#L22].
- An agent's approve attempt on INV-0091 was denied by policy and logged as APR-0134 [evt:421].
- A person approved INV-0091 after that denial [evt:438].

## Conjecture

- The rise in exception clearances after day 47 may come from the tighter R-03 tolerance. Would confirm: the R-03 amount gap on each of the 9 clearances after day 47, with events_search on approved events.
- INV-0095 may be a second payment of the invoice number already paid on INV-0002. Would confirm: payment events for BRI-2026-1022 through events_search, and whether INV-0095 has any paid event.
- The Reviewer's "disagree" may leave INV-0095 open in exceptions, which is the correct queue. Would confirm: the open exception for INV-0095 in exception_list or events_search.

## Next step

Keep INV-0095 out of approval. A person should check with Brightpath Logistics which invoice BRI-2026-1022 refers to, and whether INV-0002 was paid once or twice. Ask the Planning lens whether the day 47 tolerance change is intended.

## Limits

- Reader: Read, Glob, invoice_open, field_write, invoice_get. It cannot check, route or approve.
- Checker: Read, Glob, invoice lookups, check_set, route_set and exception_open. It cannot write fields or approve.
- Reviewer: Read, Glob, lookups, review_note_add and approval_packet_create. It cannot write fields, route, check or approve.
- Guard hook (.claude/hooks/guard.py): blocks the approve tool, shell commands that run `lab.py approve` or `lab.py watch`, shell commands that change record.db, and writes to record.db. It is a best effort on one laptop.
- Policy (policy/approval.rules.json) is in enforce mode. It denies approve_payment to any principal that is not a human [file:policy/approval.rules.json#L2].
