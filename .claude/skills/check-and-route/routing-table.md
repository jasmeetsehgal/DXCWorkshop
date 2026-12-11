# Routing table

Apply the rules from top to bottom. The first rule that matches decides the queue. Source: routing_rules_get.

| Order | Rule | What it checks | Queue | Check status | Exception |
|---|---|---|---|---|---|
| 1 | R-04 | The vendor already has an invoice with the same invoice number | exceptions | duplicate | duplicate |
| 2 | R-02 | No purchase order reference, or the PO is not found | exceptions | missing_po | missing_po |
| 3 | R-03 | The invoice total differs from the PO amount by more than $1.00 | exceptions | mismatch | po_mismatch |
| 4 | R-01 | The total is $5,000.00 or more | review | matched | none |
| 5 | R-05 | No other rule applied | standard | matched | none |

Note: R-03 used to allow a gap of 1% of the PO. It now allows a flat $1.00.
