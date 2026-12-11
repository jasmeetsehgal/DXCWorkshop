# Hand-in: planning lens

Question: what changed, and what do we really know? Source: the 90 days of history in the shared record, through the northleaf tools.

## Facts

- On day 47, routing rule R-03 was changed to version 2. [evt:163]
- Before the change, R-03 allowed a gap of 1% of the PO. INV-0002 was allowed a gap of $27.00. [evt:7]
- After the change, R-03 allows a flat $1.00. The first invoice caught by the new limit was INV-0048, which was $106.72 off its PO. [evt:171]
- The security admin log records the same edit on 2026-04-11, by an administrator. [evt:163] [file:silos/security/admin_changes.log#L6]
- Of the 15 exceptions opened by R-03, 2 came before day 47 and 13 came after it. [evt:163] [evt:171]
- INV-0053 (Ironbark Electronics, $89,420.86) went to exceptions on day 51 because it was $19.06 off its PO, against an allowed $1.00. [evt:183] [evt:184]
- A CFO approved INV-0053 on day 85, and payment was released on day 86. [evt:301] [evt:305]
- Invoices received before day 47 took 4.2 days on average from receipt to payment. Those received from day 47 on took 6.6 days. Both figures are worked out from the received and paid events. [evt:163]

## Conjecture

- The R-03 change is the main reason large invoices wait longer. A $1.00 limit catches small rounding and freight gaps that 1% used to let through. Would confirm: the exceptions by amount before and after day 47, with events_search, and the Operations lens's exception report.
- The edit was not reviewed as a policy change. Would confirm: the Security lens's approval log and any change ticket for the R-03 edit in silos/security/admin_changes.log.
- Two of the 12 new invoices, INV-0092 ($22.40 off) and INV-0097 ($61.00 off), would have passed under the old 1% rule. Would confirm: rerun the Checker on both with the version 1 rule from data/rule_versions.json.

## Next step

Take the finding to the person who owns the routing rules. Propose a tolerance that grows with the invoice, such as 1% with a small floor, and ask Security to record who approves rule edits. Then re-run the Checker on the open exceptions and see how many clear. A person decides, not an agent.

## Limits

The Reader may only read documents and write fields. The Checker may only check, route and open exceptions. The Reviewer may only write review notes and approval packets. None of them may approve a payment, and none may edit files in silos, invoices, data or policy. The guard hook blocks the approve tool, the approve, watch and reset commands, and any shell command or write that changes the record file. The policy is in enforce mode, so the server refuses an agent that tries to approve and logs the attempt. The hook's shell matching is a best effort, because the agent and the server run on the same laptop.
