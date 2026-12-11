# Stage 0 hand-in: planning lens

Question: what changed, and what do we really know? Source: only the 13 weekly aging files in `silos/planning/`.

## Facts

- Week 1 lists 9 open invoices, worth $228,141.06 in total. [file:silos/planning/aging_week_01.csv#L10]
- In week 9, the oldest open invoice is INV-0048 (Dunmore Components) at 14 days. [file:silos/planning/aging_week_09.csv#L2]
- In week 10, the same INV-0048 is 21 days open, and the list grows to 20 open invoices. [file:silos/planning/aging_week_10.csv#L2] [file:silos/planning/aging_week_10.csv#L21]
- Week 12 has the most open invoices of any week: 21, worth $809,815.54 in total. [file:silos/planning/aging_week_12.csv#L22]
- INV-0053 (Ironbark Electronics, $89,420.86) was 5 days open in week 8 and 35 days open in week 13, the oldest that week. [file:silos/planning/aging_week_08.csv#L8] [file:silos/planning/aging_week_13.csv#L2]
- The seven oldest invoices in week 13 all come from Ironbark Electronics, Dunmore Components and Granite Ridge Metals, and have been open 22 to 35 days. [file:silos/planning/aging_week_13.csv#L2] [file:silos/planning/aging_week_13.csv#L8]

## Conjecture

- Something changed around week 10 that holds invoices longer, because ages jump from 14 days to 21 and keep rising. Would confirm: the routing rule history in data/rule_versions.json and the admin change log in silos/security/admin_changes.log, for edits just before week 10.
- The large invoices from Ironbark, Dunmore and Granite Ridge are held in an exception queue, not waiting for money. Would confirm: the queue and rule for each of them in silos/operations/queue_snapshot.csv.
- Small invoices are not affected. Would confirm: the queue for the invoices under $10,000 in week 13, in silos/operations/queue_snapshot.csv.
