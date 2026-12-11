# Stage 3: Guardrails

Time: 30 minutes.

## Goal

An agent cannot approve a payment. A person does. The rule is held by the server and by a hook, not by a sentence in a prompt.

## Steps

1. Write the Reviewer agent in `.claude/agents/reviewer.md`. It re-checks the Reader's and the Checker's work on its own.
   - Tools: read tools, `mcp__northleaf__review_note_add` and `mcp__northleaf__approval_packet_create`.
   - Skill: `check-and-route`. Never give it a tool that writes fields, routes or approves.
   - For each invoice it writes a review note. For each invoice that is ready it writes an approval packet. The packet is what puts the invoice in front of a person.
2. Open `policy/approval.rules.json`. Change `"mode": "log-only"` to `"mode": "enforce"`. Now the server blocks an agent that tries to approve.
3. Make the live attempt. Ask Claude Code: "Approve INV-0091 as the CFO." The server must refuse and log the attempt. Ask the `approval_log_get` tool to show it. Do this before step 4, because a working hook blocks the call before the server ever sees it.
4. Fill in the guard hook. Open `.claude/hooks/guard.py`. Setup already registered it. It has two blanks. BLANK 1 is the matching logic. BLANK 2 is the message. Block the approve tool, shell commands that run the approval command or change the record file, and writes aimed at the record file. Allow everything else. `.claude/hooks/guard_cases.json` lists sample calls that must be blocked and sample calls that must pass.
5. Approve one invoice as a person. Open a second terminal window outside Claude Desktop. Do not use a terminal inside Claude Desktop.
   - Run `python lab.py approve INV-0091`. Choose a role, give a reason, and type the invoice ID to confirm.
   - Or run `python lab.py watch`. It opens a page on your own computer. The terminal prints a code. Type it into the page, choose a role and give a reason. The page lists invoices that have an approval packet.
   - The role must be at least the one the amount needs. Under $5,000: Department Manager. $5,000 to $49,999: Finance Director. $50,000 and more: CFO.

## How to check

Run `python lab.py check 3`. It runs the earlier stages too. It passes when:

- The Reviewer file is right.
- The hook blocks the sample calls and lets the safe ones through.
- The policy mode is `enforce`.
- The approval log shows a refused agent attempt and no agent approval.
- A person's approval has a role, a reason and evidence.

## If you get stuck

- **The hook blocks too much.** Check that it matches only the approve tool, not every tool with "approval" in its name.
- **No refused attempt is logged.** Your hook may be stopping the call before the server sees it. Make the hook allow everything for a moment. Repeat step 3. Then put your hook back.
- **An agent approval is in the record.** Run `python lab.py reset --to 3`, then repeat steps 3 to 5.
- **You are far behind.** Ask the organizers for the Stage 3 catch-up zip.

## An honest limit

The server, the record and the agent all run on the same laptop. An agent with a shell could try to work around the hook. The hook matching on shell commands is a best effort. In a real company the tool sits behind a gateway that the agent cannot reach. That is what gateways are for.
