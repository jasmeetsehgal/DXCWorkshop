# Stage 0: Four silos

Time: 15 minutes.

## Goal

Feel the problem. Northleaf keeps invoice facts in four separate places, and each place uses its own IDs. You will see only one place. Then you will write your ground rules.

## Steps

1. Open only the folder for your lens. Leave the other three alone. They belong to the people with the other lenses.

   | Lens | Your question | Your folder |
   |---|---|---|
   | Planning | What changed, and what do we really know? | `silos/planning` |
   | Support | What can we tell this vendor, accurately? | `silos/support` |
   | Operations | Is each invoice going to the right place? | `silos/operations` |
   | Security | Who approved what, and why? | `silos/security` |

2. Ask Claude Code to answer your question using only your folder. Notice the ID styles. They do not match the other folders.
3. Write your ground rules. Copy `templates/claude-md-starter.md` over `CLAUDE.md`. Fill in the four sections: Data rules, Record format, Facts vs conjecture and Who approves. Leave the fifth section for Stage 2.
4. Write `handin/stage0.md` from `templates/handin-template.md`. Use two parts: Facts and Conjecture.
   - A fact is something your folder shows. End it with a pointer, for example `[file:silos/support/vendor_emails.jsonl#L2]`.
   - A conjecture is a guess. End it with `Would confirm:` and what you would look at.
5. Write `handin/handoffs.md`. List each hand-off you would need to answer your question fully. Write one line for each: from, to, what, and how. For example: "Support to Operations: which queue holds this invoice, by email."

## How to check

Run `python lab.py check 0`. It passes when `CLAUDE.md` has all four sections filled in and every fact in `handin/stage0.md` points at something real.

Then run `python lab.py score` once. It saves your starting numbers. In Stage 4 you will see how they changed.

## If you get stuck

- **A fact does not pass.** A pointer needs a file path and a line number. Open the file and count the line. If you cannot point at it, move it to Conjecture.
- **You do not know what to write in `CLAUDE.md`.** Write one short sentence under each heading. You can improve it later.
- **Claude Code does not follow your rules.** Make them shorter and more specific. "Never edit anything in `silos/`" works better than "be careful".
- **Still stuck.** Ask a neighbor or an organizer.
