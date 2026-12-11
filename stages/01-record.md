# Stage 1: One shared record

Time: 35 minutes.

## Goal

Keep one record for each invoice, with the source of every value. Then ask your question again and see how the answer changes.

## Steps

1. Run `python lab.py load-history`. It joins the four silos into one shared record. It prints how many IDs there were before and after.
2. Write the Reader agent. Copy `templates/agent-card.md` to `.claude/agents/reader.md` and fill it in.
   - Name it `reader`. List its tools one by one: `Read`, `Glob`, `mcp__northleaf__invoice_open` and `mcp__northleaf__field_write`. You may add read tools such as `mcp__northleaf__invoice_get`.
   - Never give it a tool that checks, routes or approves.
   - List the skill `read-invoice`. Do not add a model line.
3. Write the `read-invoice` skill. Make the folder `.claude/skills/read-invoice/` and copy `templates/skill-skeleton.md` into it as `SKILL.md`. It should say:
   - The five fields are `vendor_name`, `invoice_number`, `po_reference`, `invoice_date` and `total`.
   - Record each value with the file and the line it came from.
   - The documents come in three layouts, and a few are messy.
   - If a field cannot be read, leave it out and say so. Never guess.
4. Run the Reader on the 12 documents in `invoices/incoming/`. For example, ask: "Use the reader agent on each file in invoices/incoming." One document at a time keeps its context small.
5. Answer your lens question again. This time use the northleaf tools, not the silo files.

## How to check

Run `python lab.py check 1`. It also runs Stage 0 again, so nothing breaks quietly. It passes when:

- The northleaf tools are reachable.
- The Reader file is right.
- All 12 invoices are in the record with the right values.
- Every value has a file and a line.

It never shows you the right values.

## If you get stuck

- **Claude does not see the northleaf tools.** Close the thread. Start a new local thread in the project (+ > Work in a local folder). Approve the server when it asks. Run `python lab.py doctor`.
- **A new agent or skill is not found.** Close the thread and start a new local thread in the project.
- **One invoice has a wrong value.** The check names the invoice. Fix your skill, then run the Reader on that one file again.
- **You want a clean start.** Run `python lab.py reset --to 1` in a terminal. It removes the Stage 1 work from the record. It keeps your agents, skills and hand-ins.
- **You are far behind.** Ask the organizers for the Stage 1 catch-up zip.
