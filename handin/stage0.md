# Stage 0 hand-in (Operations lens)

Question: Is each invoice going to the right place?
Source: silos/operations only.

## Facts

- The routing rules were last marked as of 2026-05-24, and they are evaluated in this order: R-04, R-02, R-03, R-01, R-05 [file:silos/operations/routing_rules_current.json#L3].
- R-01 sends any amount at or above $5,000 to the review queue [file:silos/operations/routing_rules_current.json#L15].
- The queue snapshot holds 12 items. Ten are in exceptions, one is in review and one is in standard [file:silos/operations/queue_snapshot.csv#L2].
- Nine items sit in exceptions under R-03, the PO amount match rule, from three vendors: Dunmore Components, Granite Ridge Metals and Ironbark Electronics [file:silos/operations/queue_snapshot.csv#L2] to [file:silos/operations/queue_snapshot.csv#L10].
- The oldest exception is Q-0001 at 34 days in the queue [file:silos/operations/queue_snapshot.csv#L2].
- Q-0010 (Fernhill Plastics) is in exceptions under R-02, the missing PO rule, and has waited 9 days [file:silos/operations/queue_snapshot.csv#L11].
- Q-0011 (Alderwick Supply) is in review under R-01 and has waited 3 days [file:silos/operations/queue_snapshot.csv#L12].
- Q-0012 (Cedarline Packaging) is in standard under R-05, the default rule, and has waited 1 day [file:silos/operations/queue_snapshot.csv#L13].

## Conjecture

- The R-03 exceptions may come from a PO tolerance that is too tight, or from POs that are out of date. Would confirm: the invoice and PO amounts for Q-0001 to Q-0009, which this snapshot does not show.
- R-01 comes after R-03 in the order, so a large invoice with a PO mismatch would land in exceptions and never reach review. Would confirm: whether the engine stops at the first rule that matches, and which of Q-0001 to Q-0009 are at or above $5,000.
- The routing rules may be out of date, since they are marked as of 2026-05-24. Would confirm: the date of the last rule change in the shared record.
