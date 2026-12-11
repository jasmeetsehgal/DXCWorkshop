# Stage 0 hand-in (Security lens)

Question: Who approved what, and why?
Source: silos/security only.

## Facts

- The approval log holds 34 approvals, APR-0100 to APR-0133, one per line [file:silos/security/approvals.log#L1] to [file:silos/security/approvals.log#L34].
- The approver role is on each line. Finance Director approved 15, CFO approved 11 and Department Manager approved 8 [file:silos/security/approvals.log#L1] to [file:silos/security/approvals.log#L34].
- Each approval gives one reason. 22 say "amount reviewed" and 12 say "exception reviewed and cleared" [file:silos/security/approvals.log#L1] and [file:silos/security/approvals.log#L2].
- No approval line names an invoice, a PO or an amount, so the log alone cannot say what was approved [file:silos/security/approvals.log#L1].
- 21 approvals fall before 2026-04-11 and 13 fall on or after it [file:silos/security/approvals.log#L21] and [file:silos/security/approvals.log#L22].
- "Exception reviewed and cleared" appears 3 times before 2026-04-11 and 9 times on or after it [file:silos/security/approvals.log#L2] and [file:silos/security/approvals.log#L22].
- Rule R-02 was edited on 2026-03-15 [file:silos/security/admin_changes.log#L3]. Rule R-03 was edited on 2026-04-11 [file:silos/security/admin_changes.log#L6]. Rule R-05 was edited on 2026-04-27 [file:silos/security/admin_changes.log#L8].
- A "Finance Director backup" approver role was added on 2026-04-20 [file:silos/security/admin_changes.log#L7].
- The same admin account made 8 of the 9 logged changes [file:silos/security/admin_changes.log#L1] and [file:silos/security/admin_changes.log#L9].

## Conjecture

- The rise in exception clearances after 2026-04-11 may follow the R-03 edit that day. Would confirm: the exception queue for the weeks before and after that date, and the R-03 rule text in the shared record.
- Five Finance Director approvals came after the backup role was added on 2026-04-20. The backup may have approved them. Would confirm: the approver account on each of those approvals in the shared record, using the approval ID.
- Approvals may link to invoices only inside the shared record. Would confirm: the approval ID on each invoice in the record, using invoice_get, once Stage 1 is done.
