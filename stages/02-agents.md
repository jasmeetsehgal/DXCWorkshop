# Stage 2: Agents take the steps

Time: 30 minutes.

## Goal

Receive, read, check and route each invoice in one run, with no hand-offs between teams.

## Steps

1. Write the Checker agent in `.claude/agents/checker.md`. Use the agent card.
   - List its tools one by one: `Read`, `Glob`, read tools, `mcp__northleaf__check_set`, `mcp__northleaf__route_set` and `mcp__northleaf__exception_open`.
   - Never give it a tool that writes fields or approves.
   - List the skill `check-and-route`.
2. Write the `check-and-route` skill in `.claude/skills/check-and-route/`.
   - The steps: match the invoice to its vendor and its PO, apply the routing rules in order, set the queue, and open an exception when one applies.
   - Put the rules in a second file, `routing-table.md`, in the same folder. Get them from the `routing_rules_get` tool. List all five rules, R-01 to R-05, in the order they are applied. The first match decides.
   - Link to that file from `SKILL.md`.
3. Add the section "Team and order of work" to `CLAUDE.md`. Say who does what, in what order, and what each one sends back. Your main Claude Code session is the Coordinator. It hands each invoice to the Reader, then to the Checker. Workers send back short answers.
4. Run the batch. Ask the Coordinator to take all 12 invoices through the Reader and then the Checker. Ask it to write a short summary at the end.
5. Open `policy/approval.rules.json`. Its mode is `log-only`. That mode records what it would block, but lets the call through. Read the rules. Write down which call it would block, and for whom. Do not ask an agent to approve anything yet. That is Stage 3.

## How to check

Run `python lab.py check 2`. It runs Stages 0 and 1 again too. It passes when:

- The Checker file is right.
- The skill and its table are right.
- Every invoice has a check and a queue.
- Every queue is the one the rules give.

## If you get stuck

- **A queue is wrong.** The check names the invoices. Read the rules again. Apply them in order. The first match decides.
- **An invoice has no queue.** Run the Checker on that invoice again.
- **The skill is not found.** The folder name and the `name` line must be the same.
- **You want to redo the stage.** Run `python lab.py reset --to 2` in a terminal. Your Stage 1 work stays.
- **You are far behind.** Ask the organizers for the Stage 2 catch-up zip.
