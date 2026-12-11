# Hand-in folder

Your written work goes here. The checks read these files, so keep the names exactly as written.

| File | Stage | What it holds |
|---|---|---|
| `stage0.md` | 0 | Facts and Conjecture from your own silo |
| `handoffs.md` | 0 | One line for each hand-off you would need: from, to, what, how |
| `lens-planning.md`, `lens-support.md`, `lens-operations.md`, `lens-security.md` | 4 | Your hand-in. Write only your own lens |
| `vendor-replies/` | 4 | Support: one reply file for each vendor question |
| `exception-report.md` | 4 | Operations: every invoice that has an exception |
| `company-handin.md` | 4 | Made by `python lab.py merge` from the four lens files |

Start from `templates/handin-template.md`. Every hand-in has four parts: Facts, Conjecture, Next step and Limits.

## Facts need a pointer

A fact is something the record or a file shows. End it with a pointer that works.

| Pointer | Points at | Example |
|---|---|---|
| `[evt:n]` | An event in the shared record | `[evt:163]` |
| `[inv:ID.field]` | A field of one invoice | `[inv:INV-0091.amount]` |
| `[file:path#Ln]` | One line of a file in this folder | `[file:silos/support/vendor_emails.jsonl#L2]` |
| `[appr:APR-n]` | One approval | `[appr:APR-0100]` |
| `[trace:n]` | One line of your trace | `[trace:57]` |

A guess is a conjecture. Put it under Conjecture. End it with `Would confirm:` and what you would look at to find out.

## Check your work

Run `python lab.py handin-check`. It names each file that needs work and says what to fix.
