# Northleaf Lab: ground rules

This folder is the Northleaf Lab. Northleaf is an invented company, so every name, number and document here is made up.
Four departments keep invoice facts in four separate places. The lab turns them into one shared record that a small team of agents works on.
Claude Code loads this file at the start of every session. Keep it short and specific.

<!--
How to use this starter: copy it over CLAUDE.md in the lab folder, then replace each "fill in" line with your own rules.
Good rules are short, specific and checkable. Write "Never edit anything in silos/", not "be careful with data".
Write only what Claude needs on every task. Long background belongs in a skill, not here. Keep the whole file under 200 lines.
-->

## Data rules

(fill in: what data the agents may read, what they may never change, and how money is written)

<!--
Ideas to adapt:
- Money is in US dollars. Amounts in the record are whole cents.
- Read the silo files only for your own lens in Stage 0.
- Never edit anything in silos/ or invoices/. Those are the originals.
- All data is invented. Never copy a real person's name into a file.
-->

## Record format

(fill in: how a value is stored in the shared record and what must come with it)

<!--
Ideas to adapt:
- Every value is written with the file and the line it came from.
- An invoice has one ID, such as INV-0091, and one vendor invoice number, such as LAR-2026-1120.
- If a field cannot be read, leave it out and say so. Never guess a value.
-->

## Facts vs conjecture

(fill in: how to write a fact, how to write a guess, and what each must carry)

<!--
Ideas to adapt:
- A fact is something the record or a file shows. It ends with a pointer: [evt:163], [inv:INV-0091.amount],
  [file:silos/support/vendor_emails.jsonl#L2], [appr:APR-0100] or [trace:57].
- A guess is a conjecture. It goes in its own section and ends with "Would confirm:" and what you would look at.
- If you cannot point at it, it is not a fact.
-->

## Who approves

(fill in: who may approve a payment, who may not, and what an approval needs)

<!--
Ideas to adapt:
- Only a person approves a payment. Agents never approve.
- Agents never run the approve command and never write to the record file directly.
- An approval needs a role at or above the one the amount requires, a reason, and evidence.
-->

## Team and order of work

(fill in: in Stage 2, say who does what, in what order, and what each one sends back)

<!--
Add this section in Stage 2. Your main Claude Code session is the Coordinator.
Say which worker gets each step, in what order, and what short answer each worker sends back.
-->
