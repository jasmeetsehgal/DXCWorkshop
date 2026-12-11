---
name: lens-security
description: How to answer the security lens question, "Who approved what, and why?", across the approval log and the shared record, find what changed and when, and write handin/lens-security.md. Use for Stage 4 security work.
---

# Security lens: who approved what, and why

1. Read the approval log in silos/security/approvals.log and the admin log in silos/security/admin_changes.log. Count approvals by role and by reason, and note the dates.
2. Read the record with the northleaf tools, not the silo files: invoice_list, events_search and approval_log_get. Link each approval to its invoice.
3. Find what changed and when. Compare the approval counts before and after each rule edit in the admin log. Cite the event that made the change, [evt:n], and the trace line, [trace:n].
4. Check every approval the batch relied on. Confirm that the approval covers the invoice it is cited for.
5. Write the facts with pointers and the conjectures with "Would confirm:". Follow the evidence-and-handin skill.
6. Write handin/lens-security.md from templates/handin-template.md.

## When something is unclear

- If a tool is not available in this thread, say so in the hand-in, list the check you could not run, and give the one prompt that would run it.
- Never approve, simulate an approval, or write to the record. Only a person approves.

## What to send back

The approvals counted, the change you found and its pointer, and any check you could not run.
