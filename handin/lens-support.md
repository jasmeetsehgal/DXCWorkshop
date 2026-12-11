# Stage 4 hand-in: Support lens

Question: What can we tell this vendor, accurately?

## Facts

- The Support silo holds 40 vendor messages from 2026-02-26 to 2026-05-24, about 20 different vendor invoice numbers. [file:silos/support/vendor_emails.jsonl#L1] [file:silos/support/vendor_emails.jsonl#L40]
- Every outbound reply in the silo is the same holding message, "We are looking into it and will reply soon", with no status. [file:silos/support/vendor_emails.jsonl#L3] [file:silos/support/vendor_emails.jsonl#L40]
- Rule R-03, the PO amount match, was changed to version 2 on day 47 (2026-04-11). [evt:163]
- Before the change, an R-03 hold allowed a difference of $27.00 on a $2,833.40 invoice. [evt:3] [evt:5]
- After the change, R-03 allowed only $1.00: GRA-2026-1302 ($95,985.13) went to exceptions for a $139.20 difference. [evt:174] [evt:175]
- GRA-2026-1302 was received on day 50 and paid on day 78, after a CFO cleared the exception. [evt:270] [evt:277]
- IRO-2026-1046 ($89,420.86) was held for a $19.06 difference and paid on day 86, 35 days after it arrived. [evt:180] [evt:183] [evt:305]
- Before the change, LAR-2026-1120 was received on day 11 and paid on day 14. [evt:39] [evt:53]
- DUN-2026-1129 and DUN-2026-1135 are held under the $1.00 limit and have no payment event. [evt:197] [evt:267]
- From 2026-04-27 the inbound messages change from "status" questions to "we have not been paid" questions, all from Granite Ridge Metals, Dunmore Components and Ironbark Electronics. [file:silos/support/vendor_emails.jsonl#L16] [file:silos/support/vendor_emails.jsonl#L39]
- Four vendors wrote between 2026-04-05 and 2026-04-19 that they cannot see invoice status "since the portal change". [file:silos/support/vendor_emails.jsonl#L8] [file:silos/support/vendor_emails.jsonl#L13]
- Brightpath asked about BRI-2026-1022 on 2026-04-08; that invoice was paid on day 9. [file:silos/support/vendor_emails.jsonl#L9] [evt:29]
- A second, different invoice with the same number BRI-2026-1022 arrived on day 91, and the Checker routed it to exceptions as a duplicate. [evt:344] [evt:400] [trace:194]

## Conjecture

- The flat $1.00 R-03 limit from day 47 is what turned large invoices from Granite Ridge, Dunmore and Ironbark into payment chases. Under the old 1 percent limit, a $139.20 difference on $95,985.13 would have passed. Would confirm: recompute the post-day-47 R-03 holds under the version 1 rule with the Operations lens, and compare with the date each vendor first chased.
- The "portal change" in early April may have stopped vendors seeing status themselves, which pushed more questions to email. Would confirm: the admin change log with the Security lens for a portal or access change near 2026-04-05.
- Brightpath may have reused BRI-2026-1022 for a new bill, so INV-0095 is not a resend. Would confirm: Brightpath's reply to our question, and their invoice numbering around 1050 to 1053.
- These vendors invoice in USD while Northleaf limits assume AUD, so some vendor amounts may be compared in the wrong currency. Would confirm: the currency on each vendor's invoices and the finance policy on currency.
- Some inbound questions, such as IRO-2026-1053 and the second EAS-2026-1071 status question, may never have had any reply. Would confirm: the full outbound mail log, not only this silo.

## Next step

Send the 20 replies in handin/vendor-replies/ (12 say paid, 7 say not paid yet, and BRI-2026-1022 asks the vendor to confirm the number) after a person reads them, so each vendor gets a real status instead of a holding message. Ask Operations and Planning to review the day-47 change to R-03 with Finance, since it is the likely cause of most payment chases. Ask Brightpath to confirm the number on its newest invoice before anyone acts on INV-0095.

## Limits

- Reader: opens a document and writes its five fields with a file and line. It cannot route, review or approve.
- Checker: sets the check, the queue and any exception. It cannot write fields, review or approve.
- Reviewer: writes review notes and approval packets only. It cannot write fields, route, edit files or approve.
- Support (this lens): reads only silos/support and the record through read tools, and writes replies that use only the vendor invoice number, date, amount and status.
- The guard hook (.claude/hooks/guard.py) blocks the approve tool, the approval and watch commands, shell commands that change the record file, and writes to it.
- The policy (policy/approval.rules.json) is in enforce mode: only human:* may approve a payment. An agent attempt was denied and logged.
