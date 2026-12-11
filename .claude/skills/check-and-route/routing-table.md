# Routing table

Apply these rules in order. The first rule that matches decides the queue.

Source of the wording: routing_rules_get (as_of_day 91), which gives the rules in effect today and their order.

Order: R-04, R-02, R-03, R-01, R-05

| Rule | Queue | Test | Wording |
|---|---|---|---|
| R-04 | exceptions | duplicate | Duplicate invoice number goes to exceptions. |
| R-02 | exceptions | missing_po | An invoice with no purchase order reference goes to exceptions. |
| R-03 | exceptions | po_match | Invoice amount must match the PO within $1.00 (flat_amount tolerance), or it goes to exceptions. |
| R-01 | review | amount_threshold | Amount at or above $5,000 goes to the review queue. |
| R-05 | standard | default | Any invoice no other rule catches goes to the standard queue. |
