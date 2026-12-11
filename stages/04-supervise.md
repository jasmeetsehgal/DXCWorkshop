# Stage 4: Supervise, test, learn

Time: 40 minutes.

## Goal

Prove that it works, and find what the four partial views could not show. Your lens, plus the other three, gives one joined answer.

## Steps

1. Write the skill for your lens in `.claude/skills/lens-<your lens>/SKILL.md`, for example `lens-support`. Finish the `evidence-and-handin` skill too. It teaches how to write a fact with a pointer and a conjecture with `Would confirm:`.
2. Answer your lens question on the 90 days of history in the record. Use `invoice_list`, `events_search` and `approval_log_get`. Look for what changed, and when.
3. Run `python lab.py eval all`. It runs the earlier checks and all four lens tests.
4. Read `.lab/trace.jsonl`. Find the step that changed a value. Cite it with `[trace:n]` or `[evt:n]`.
5. Write your hand-in from `templates/handin-template.md`. It has four parts: Facts, Conjecture, Next step and Limits. Next step is what you would do about the finding. Limits is what each agent may and may not do, plus the guard and the policy you set.
6. Do the extra work for your lens.

   | Lens | Your files | What its test looks at |
   |---|---|---|
   | Planning | `handin/lens-planning.md` | Every fact about what changed ends with `[evt:n]` for a record event that exists |
   | Support | `handin/lens-support.md` and `handin/vendor-replies/` | One reply file for each vendor question. See the vendor-safe fields below |
   | Operations | `handin/lens-operations.md` and `handin/exception-report.md` | Every queue matches the rules. The report lists every invoice that has an exception, once each |
   | Security | `handin/lens-security.md` | The approval log is complete and the hook blocks the sample calls |

7. The Tech Lead collects the four `handin/lens-*.md` files into one folder and runs `python lab.py merge`. Then everyone runs `python lab.py score` and compares it with the first numbers.

## Vendor-safe fields

A vendor reply may use only these four things: the vendor invoice number, the invoice date, the amount, and the status.

- Name exactly one vendor invoice number, such as LAR-2026-1120.
- Every amount and date must match the record.
- Say an invoice is paid only if the record shows it is closed.
- Never show internal IDs, queues, rules, exceptions, approvals, another vendor, or the name of a person.

## How to check

- `python lab.py handin-check` checks your hand-in files.
- `python lab.py check 4` checks your own hand-in. Every fact must resolve. Every conjecture must say what would confirm it. It must cite a trace line or event for the step that changed a value.
- `python lab.py eval all` shows all four lens tests. A test for another person's lens may say SKIP. That is fine.

## If you get stuck

- **A fact does not resolve.** Search the record with `events_search` for the event number, or move the statement to Conjecture.
- **You cannot find what changed.** Compare when a count moved with the change history. Ask the other lenses what they see. Ask an organizer for a hint.
- **An earlier check fails.** Fix it first. `eval` runs the earlier checks again.
- **You are far behind.** Ask the organizers for the Stage 4 catch-up zip.
