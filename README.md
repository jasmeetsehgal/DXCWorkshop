# Northleaf Lab

In 3 hours you will turn four separate data copies into one shared record. A small team of AI agents will work on it. A person, never an agent, approves every payment.

Northleaf is an invented company. Every name, number and document is made up.

## Set up (before the event)

You need Windows 11 or a recent Mac, Python 3.10 or newer, and an Enterprise Claude account.

1. Install Claude Desktop from claude.ai/download, update it, and sign in with your own Enterprise Claude account.
2. Unzip the folder on your own computer, not a network drive. Open a terminal in it. On a Mac, type `python3` wherever this page says `python`.
3. Run `python lab.py setup --lens operations`. The lenses are planning, support, operations and security. Then run `python lab.py doctor`. Fix every line that says FAIL.
4. In Claude Desktop, open Settings > Code. Turn on "Let your phone and claude.ai start sessions here" and "Keep this computer awake for Remote Control". Add the lab folder to the list.
5. Open the Code tab, then Projects > New project. Leave Project coordinator on. In the project, choose + > Work in a local folder and pick the lab folder. Send this first message exactly: `Work on this computer, in this folder, one thread at a time.` Choose Allow once if Claude asks to work in the folder. Choose Yes to trust it. Approve the northleaf server when it asks.

Keep Claude Desktop open and the computer awake while you work. Run `python lab.py approve`, `reset` and `watch` in a terminal window outside Claude Desktop.

Never put a password, key or token in this folder.

## On the day

Run `python lab.py stage 0` to read the first brief. Each brief says what to do and how to check it. You keep one lens all day.

| Stage | What you do | Time |
|---|---|---|
| 0 | Meet the four silos, set ground rules | 15 minutes |
| 1 | Build one shared record and the Reader | 35 minutes |
| 2 | Add the Checker and the routing table | 30 minutes |
| 3 | Add the Reviewer, a guard and a person's approval | 30 minutes |
| 4 | Test, find what changed, hand in | 40 minutes |

## Commands

| Command | What it does |
|---|---|
| `python lab.py stage 2` | Shows the brief for a stage |
| `python lab.py check 2` | Checks that stage and earlier ones |
| `python lab.py score` | Shows your four counts |

## Japanese

You may write in Japanese. Keep the template headings, `Would confirm:` and every pointer in English.

## If something goes wrong

Run `python lab.py doctor` first. It says what to fix. If you fall behind, the organizers hand out a catch-up zip for each stage.
