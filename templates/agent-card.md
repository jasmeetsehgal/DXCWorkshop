---
name: your-agent-name
description: (fill in: one sentence that says what this agent does and when to use it)
tools: (fill in: list the tools one by one, separated by commas)
skills: (fill in: the one skill this agent needs)
---

<!--
How to use this card: copy it to .claude/agents/<name>.md, for example .claude/agents/reader.md.
Everything above the second --- line is the header. Everything below it is the agent's instructions.

Header rules:
- name: lowercase letters and hyphens, the same as the agent you are writing (reader, checker or reviewer).
- tools: list every tool by name. If you leave this line out, the agent gets every tool, including ones it must not have.
  Northleaf tools are written mcp__northleaf__<tool>, for example mcp__northleaf__invoice_get.
  Never use mcp__northleaf__* and never list a tool the agent should not use. Never list Agent.
- skills: agents do not inherit skills. List the skill by name, for example read-invoice.
- Do not add a model line. The agent uses the model of your session.

Keep each part below to a few sentences. A short, clear card works better than a long one.
-->

## Objective

(fill in: the one job this agent does, in one or two sentences)

## Output format

(fill in: what the agent sends back to the Coordinator, and how short it must be)

## Tools

(fill in: which tools the agent uses and what it uses each one for)

## Boundaries

(fill in: what the agent must never do, and what it does when it is unsure)
