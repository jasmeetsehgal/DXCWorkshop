---
name: evidence-and-handin
description: How to write a hand-in fact with a working pointer and a conjecture with "Would confirm:", and how to fill the four hand-in parts. Use when you write or check any handin/ file.
---

# Evidence and hand-in

1. Write a fact only when you can point at it. Use one of these pointers: [evt:n] for a record event, [trace:n] for a line in .lab/trace.jsonl, [inv:INV-0091.total] for a field, [appr:APR-0101] for an approval, [file:silos/security/approvals.log#L2] for a line in a file.
2. For a step that changed a value, cite the trace or event that made the change. For example: [trace:248] for the re-route of INV-0095.
3. If you cannot point at it, move the statement to Conjecture. End each conjecture with "Would confirm:" and say what you would look at.
4. Write the four parts in this order: Facts, Conjecture, Next step, Limits. Use templates/handin-template.md.
5. Name no real person. Use roles, such as Finance Director, or an ID.
6. Run `python lab.py handin-check` and `python lab.py check 4` before you report.

## When something is unclear

- A pointer does not resolve: find the right event with events_search, or move the statement to Conjecture.
- You cannot see a tool you need: say which pointer you could not check. Do not guess it.

## What to send back

The number of facts, the number of conjectures, and any pointer that did not resolve.
