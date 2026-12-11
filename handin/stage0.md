# Stage 0 hand-in: planning lens

## Facts

- Week 1 had 9 open invoices worth $228,141.06 in total. [file:silos/planning/aging_week_01.csv#L2]
- Week 13 had 18 open invoices worth $657,805.89 in total. [file:silos/planning/aging_week_13.csv#L2]
- Seven invoices of $50,000 or more are open in week 13. Together they are $519,720.91. [file:silos/planning/aging_week_13.csv#L3]
- Ironbark Electronics has 4 open invoices in week 13, worth $256,989.00. [file:silos/planning/aging_week_13.csv#L2]
- INV-0053 (Ironbark, $89,420.86) was open in week 8 with 5 days open, and in week 13 with 35 days open. [file:silos/planning/aging_week_08.csv#L8]
- The same INV-0053 row shows 35 days open in week 13. [file:silos/planning/aging_week_13.csv#L2]
- 56 of the 90 invoice IDs appear in more than one weekly file. [file:silos/planning/aging_week_02.csv#L2]

## Conjecture

- The large Ironbark, Dunmore and Granite Ridge invoices are stuck in an exception queue. Would confirm: the queue snapshot in silos/operations/queue_snapshot.csv and the rule each queue item uses.
- INV-0053 has no approval yet, which is why it keeps aging. Would confirm: the approval log in silos/security/approvals.log and the crosswalk in data/crosswalk.csv for INV-0053.
