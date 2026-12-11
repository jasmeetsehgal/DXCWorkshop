# Northleaf Lab: ground rules

This folder is the Northleaf Lab. Northleaf is an invented company, so every name, number and document here is made up.
Four departments keep invoice facts in four separate places. The lab turns them into one shared record that a small team of agents works on.
Claude Code loads this file at the start of every session. Keep it short and specific.

## Data rules

- Money is in US dollars. Write every amount as whole cents, for example 5000.00 dollars is 500000 cents.
- Read only silos/security for the security lens, unless a stage brief says otherwise.
- Never edit anything in silos/, invoices/, data/, policy/ or evals/. Those are the originals and the rules.
- Never copy a real person's name into a file. All data here is invented.

## Record format

- Every value you write carries the file and the line it came from, for example [file:silos/security/approvals.log#L2].
- An invoice has one ID, such as INV-0091, and one vendor invoice number, such as LAR-2026-1120. Keep the two apart.
- If a field cannot be read, leave it out and say so. Never guess a value.

## Facts vs conjecture

- A fact is something a file or the shared record shows. It ends with a pointer such as [evt:163], [inv:INV-0091.amount], [file:silos/support/vendor_emails.jsonl#L2], [appr:APR-0100] or [trace:57].
- A guess goes under a Conjecture heading. It ends with "Would confirm:" and says what you would look at to find out.
- If you cannot point at it, it is not a fact. Move it to Conjecture.

## Who approves

- Only a person approves a payment, by running the approve command in their own terminal.
- Agents never run the approve command, never simulate it, and never write approvals to the record file directly.
- An approval needs a person's name, a reason, and the evidence pointers that support it.

## Team and order of work

- The Coordinator is your main Claude Code session. It takes each invoice in turn, from invoices/incoming, and hands it to the Reader, then to the Checker. It writes a short summary at the end.
- The Reader (reader agent) reads one file and records its five fields with sources. It sends back one line.
- The Checker (checker agent) checks one recorded invoice, applies the routing table in order and sets its queue. It sends back one line.
- A person approves payments, in their own terminal, and no agent does.
- Workers send back short answers. Nothing is sent back in full unless the Coordinator asks.

