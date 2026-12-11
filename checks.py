"""The automatic checks. Each check looks at files, the record, the trace or a hook,
never at the exact words a model used. Each returns one plain result.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
import re
import sqlite3
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import agentfiles
import pointers

# The record, rules and policy code live in server/ next to this file. They use only the standard library.
_SERVER = Path(__file__).resolve().parent / "server"
if _SERVER.is_dir() and str(_SERVER) not in sys.path:
    sys.path.insert(0, str(_SERVER))
import policy as policy_module  # noqa: E402
import rules_engine  # noqa: E402
import store as store_module  # noqa: E402


@dataclass(frozen=True)
class CheckResult:
    id: str
    passed: bool
    message: str
    fix: str = ""
    skipped: bool = False  # not judged on this laptop; neither a pass nor a failure


def _names(items: list[str]) -> str:
    return ", ".join(items)


def _record(root: Path) -> Path:
    return root / ".lab" / "record.db"


# --- stage 0 ----------------------------------------------------------------------

CLAUDE_MD_SECTIONS = ["Data rules", "Record format", "Facts vs conjecture", "Who approves"]
CLAUDE_MD_LIMIT = 200
HEADING_LINE = re.compile(r"^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$")
COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)


def _heading_key(title: str) -> str:
    """'Facts vs. Conjecture' and 'facts versus conjecture' are the same heading."""
    key = re.sub(r"[^a-z ]", "", title.lower().replace("versus", "vs"))
    return re.sub(r"\s+", " ", key).strip()


def _section_bodies(text: str) -> dict[str, str]:
    """Heading key -> the text under it, up to the next heading of the same or a higher level."""
    lines = COMMENT.sub("", text).splitlines()
    bodies: dict[str, str] = {}
    for index, line in enumerate(lines):
        match = HEADING_LINE.match(line)
        if not match:
            continue
        level, body = len(match.group(1)), []
        for later in lines[index + 1:]:
            other = HEADING_LINE.match(later)
            if other and len(other.group(1)) <= level:
                break
            body.append(later)
        bodies.setdefault(_heading_key(match.group(2)), "\n".join(body))
    return bodies


def _is_filled(body: str, minimum: int = 4) -> bool:
    """Real text: not blank and not a 'fill in' placeholder, with at least this many words."""
    kept = [line for line in body.splitlines() if line.strip() and "fill in" not in line.lower()]
    return pointers.word_count(" ".join(kept)) >= minimum


def check_s0_1(root: Path) -> CheckResult:
    """S0-1: CLAUDE.md has the four ground-rule sections, filled in, and is under 200 lines."""
    path = root / "CLAUDE.md"
    if not path.is_file():
        return CheckResult("S0-1", False, "There is no CLAUDE.md in the lab folder.",
                           "Copy templates/claude-md-starter.md to CLAUDE.md, then fill in its four sections.")
    text = path.read_text(encoding="utf-8")
    total = len(text.splitlines())
    if total >= CLAUDE_MD_LIMIT:
        return CheckResult("S0-1", False, f"CLAUDE.md has {total} lines. Keep it under {CLAUDE_MD_LIMIT}.",
                           "Cut what Claude does not need on every task. Short and specific works best.")
    bodies = _section_bodies(text)
    missing = [t for t in CLAUDE_MD_SECTIONS if _heading_key(t) not in bodies]
    if missing:
        return CheckResult("S0-1", False, f"CLAUDE.md has no section called: {_names(missing)}.",
                           f"Add a heading for each missing section to CLAUDE.md, for example ## {missing[0]}.")
    empty = [t for t in CLAUDE_MD_SECTIONS if not _is_filled(bodies[_heading_key(t)])]
    if empty:
        return CheckResult("S0-1", False, f"These CLAUDE.md sections are empty or not filled in: {_names(empty)}.",
                           "Write at least one real sentence under each heading in CLAUDE.md.")
    return CheckResult("S0-1", True, f"CLAUDE.md has all four sections and {total} lines.")


# --- stage 1 ----------------------------------------------------------------------

TOOL_GROUPS = {
    "read": ["invoice_get", "invoice_list", "events_search", "vendor_get", "po_get", "routing_rules_get",
             "approval_log_get"],
    "reader": ["invoice_open", "field_write"],
    "checker": ["check_set", "route_set", "exception_open"],
    "reviewer": ["review_note_add", "approval_packet_create"],
    "coordinator": ["summary_write"],
    "person": ["approve_payment"],
}
EXPECTED_TOOLS = sorted(name for names in TOOL_GROUPS.values() for name in names)
SERVER_WIDE = re.compile(r"mcp__northleaf(__\*)?", re.IGNORECASE)
SKILL_NAME = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
SKILL_LINE_LIMIT = 500


def lab_python(root: Path) -> str:
    """The lab's own Python if setup made one, else the Python running the check. Never resolve() it."""
    sub = ("Scripts", "python.exe") if os.name == "nt" else ("bin", "python")
    venv = root / ".venv" / sub[0] / sub[1]
    return str(venv) if venv.exists() else sys.executable


def list_server_tools(root: Path, python: str | None = None, timeout: int = 90) -> list[str]:
    """Start the server the way Claude Code does and return its tool names ([] if it cannot start)."""
    try:
        run = subprocess.run([python or lab_python(root), str(root / "lab.py"), "_list-tools"], capture_output=True,
                             text=True, timeout=timeout, cwd=root)
        names = json.loads(run.stdout)
        return sorted(str(n) for n in names) if isinstance(names, list) else []
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return []


def check_s1_1(root: Path, python: str | None = None, lister: Callable[[Path], list[str]] | None = None) -> CheckResult:
    """S1-1: northleaf is registered for Claude Code, the server starts and lists the 16 tools."""
    try:
        servers = json.loads((root / ".mcp.json").read_text(encoding="utf-8")).get("mcpServers", {})
    except (OSError, json.JSONDecodeError, AttributeError):
        return CheckResult("S1-1", False, "The file .mcp.json is missing or damaged, so Claude Code cannot see the tools.",
                           "Run: python lab.py setup")
    if "northleaf" not in servers:
        return CheckResult("S1-1", False, "The northleaf server is not listed in .mcp.json.", "Run: python lab.py setup")
    names = (lister or (lambda r: list_server_tools(r, python)))(root)
    if not names:
        return CheckResult("S1-1", False, "The northleaf server did not start.",
                           "Run: python lab.py doctor, and fix the first line that says FAIL.")
    missing = [n for n in EXPECTED_TOOLS if n not in names]
    if missing or len(names) != len(EXPECTED_TOOLS):
        return CheckResult("S1-1", False, f"The server lists {len(names)} tools, not {len(EXPECTED_TOOLS)}."
                           + (f" Missing: {_names(missing)}." if missing else ""),
                           "Copy the server folder back from the zip.")
    return CheckResult("S1-1", True, f"The northleaf server starts and lists all {len(EXPECTED_TOOLS)} tools.")


@dataclass(frozen=True)
class AgentRule:
    name: str
    title: str
    check_id: str
    own: list[str]            # the record-changing tools this agent may have
    skill: str                # the skill its header must list
    may_not: str              # one plain sentence for the failure message
    blocked_builtins: tuple[str, ...] = ()


CARD_PARTS = [("objective", "Objective"), ("output format", "Output format"), ("tools", "Tools"),
              ("boundaries", "Boundaries")]
RECORD_WRITES = {t for key in ("reader", "checker", "reviewer", "coordinator", "person") for t in TOOL_GROUPS[key]}
READER_RULE = AgentRule("reader", "Reader", "S1-2", TOOL_GROUPS["reader"], "read-invoice",
                        "The Reader may not check, route or approve.")


def check_agent(root: Path, rule: AgentRule) -> CheckResult:
    """A subagent file: found by its name, a real header, a short explicit tool list, and the four card parts."""
    def fail(message: str, fix: str) -> CheckResult:
        return CheckResult(rule.check_id, False, message, fix)

    found = agentfiles.find_agent(root, rule.name)
    if not found:
        return fail(f"There is no {rule.title} agent file with the name '{rule.name}'.",
                    f"Create .claude/agents/{rule.name}.md from the agent card template. Its header needs name: {rule.name}.")
    path, header, body = found
    rel = path.relative_to(root).as_posix()
    if not str(header.get("description", "")).strip():
        return fail(f"{rel} has no description.", "Add a description: line to the header. Say when to use this agent.")
    if "tools" not in header or not agentfiles.as_list(header["tools"]):
        return fail(f"{rel} has no tools list, so the {rule.title} would get every tool.",
                    "Add a tools: line to the header and list only the tools this agent needs.")
    entries = agentfiles.as_list(header["tools"])
    if any(e == "*" or SERVER_WIDE.fullmatch(e) for e in entries):
        return fail(f"The {rule.title} tool list gives it the whole northleaf server or every tool.",
                    "List the tools one by one in tools:, for example mcp__northleaf__invoice_get.")
    bases = [agentfiles.tool_base(e) for e in entries]
    banned = sorted({b for b in bases if (b in RECORD_WRITES and b not in rule.own) or b in rule.blocked_builtins})
    if banned:
        return fail(f"The {rule.title} tool list includes tools it must not have: {_names(banned)}. {rule.may_not}",
                    f"Remove them from tools: in {rel}. List only what the {rule.title} needs.")
    if any(b in ("Agent", "Task") for b in bases):
        return fail(f"The {rule.title} tool list includes the Agent tool, which lets it start other agents.",
                    f"Remove Agent from tools: in {rel}.")
    if str(header.get("model", "inherit")).strip().lower() not in ("", "inherit"):
        return fail(f"{rel} sets a model.", "Remove the model: line so the agent uses the model of your session.")
    if rule.skill not in agentfiles.as_list(header.get("skills")):
        return fail(f"{rel} does not list the {rule.skill} skill.",
                    f"Add a skills: list with {rule.skill} to the header. Agents do not inherit skills.")
    bodies = _section_bodies(body)
    weak = [title for key, title in CARD_PARTS if not _is_filled(bodies.get(key, ""), 3)]
    if weak:
        return fail(f"The {rule.title} card is missing or has an empty part: {_names(weak)}.",
                    "Write a heading and at least one sentence for each part: Objective, Output format, Tools, Boundaries.")
    return CheckResult(rule.check_id, True, f"The {rule.title} file {rel} is valid and its tools are limited.")


def check_s1_2(root: Path) -> CheckResult:
    """S1-2: the Reader file is valid and its tools cannot check, route or approve."""
    return check_agent(root, READER_RULE)


def check_skill(root: Path, check_id: str, name: str,
                folder: str = ".claude/skills") -> tuple[CheckResult | None, Path | None]:
    """A skill folder: SKILL.md with a valid header whose name matches the folder, under 500 lines."""
    rel = f"{folder}/{name}/SKILL.md"

    def fail(message: str, fix: str) -> tuple[CheckResult, None]:
        return CheckResult(check_id, False, message, fix), None

    text = agentfiles.read_text(root / rel)
    if text is None:
        return fail(f"The skill {name} is missing.", f"Create {rel} from the skill template.")
    parsed = agentfiles.split_header(text)
    if not parsed:
        return fail(f"{rel} has no header.", "Start the file with a header between two --- lines, with name and description.")
    header, body = parsed
    found = str(header.get("name", "")).strip()
    if not found or len(found) > 64 or not SKILL_NAME.fullmatch(found):
        return fail(f"The skill name '{found}' is not valid.",
                    "Use only lowercase letters, numbers and single hyphens, up to 64 characters.")
    if found != name:
        return fail(f"The skill name '{found}' does not match its folder '{name}'.", f"Set name: {name} in the header.")
    if not str(header.get("description", "")).strip():
        return fail(f"{rel} has no description.", "Add a description: line. Say what the skill does and when to use it.")
    if pointers.word_count(body) < 10:
        return fail(f"{rel} has almost no instructions.", "Write the steps the agent should follow under the header.")
    total = len(text.splitlines())
    if total >= SKILL_LINE_LIMIT:
        return fail(f"{rel} has {total} lines. Keep it under {SKILL_LINE_LIMIT}.",
                    "Move long reference material into a resource file in the same folder and link to it.")
    return None, root / rel


def check_s1_3(root: Path) -> CheckResult:
    """S1-3: the read-invoice skill is valid."""
    problem, _ = check_skill(root, "S1-3", "read-invoice")
    return problem or CheckResult("S1-3", True, "The read-invoice skill has a valid header and is short enough.")


def _open_record(root: Path) -> sqlite3.Connection | None:
    path = _record(root)
    if not path.is_file():
        return None
    try:
        conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
        conn.execute("SELECT 1 FROM meta")
        return conn
    except sqlite3.Error:
        return None


NO_RECORD = "Run: python lab.py load-history"


def check_s1_4(root: Path) -> CheckResult:
    """S1-4: all 12 incoming invoices are in the record with the right values (compared by salted hash)."""
    try:
        expected = json.loads((root / "evals" / "expected.sha256.json").read_text(encoding="utf-8"))
        salt, wanted = expected["salt"], expected["fields"]
    except (OSError, json.JSONDecodeError, KeyError, TypeError):
        return CheckResult("S1-4", False, "The file evals/expected.sha256.json is missing or damaged.",
                           "Copy evals/expected.sha256.json back from the zip.")
    conn = _open_record(root)
    if conn is None:
        return CheckResult("S1-4", False, "The shared record is not loaded.", NO_RECORD)
    try:
        invoices = conn.execute("SELECT invoice_id, source_file FROM invoice WHERE origin = 'incoming'").fetchall()
        latest: dict[tuple[str, str], str] = {}
        for inv, field, value in conn.execute("SELECT invoice_id, field, value FROM field_value ORDER BY id"):
            latest[(inv, field)] = value
    finally:
        conn.close()
    by_file: dict[str, list[str]] = {}
    for inv, source in invoices:
        by_file.setdefault(re.split(r"[\\/]", source or "")[-1], []).append(inv)
    good, bad, twice = 0, [], []
    for name in sorted(wanted):
        ids = by_file.get(name, [])
        if len(ids) > 1:
            twice.append(name)
        elif not ids:
            bad.append(f"{name} (not read)")
        else:
            off = [f for f, digest in sorted(wanted[name].items())
                   if (ids[0], f) not in latest
                   or hashlib.sha256(f"{salt}|{name}|{f}|{latest[(ids[0], f)]}".encode()).hexdigest() != digest]
            if off:
                bad.append(f"{name} ({', '.join(off)})")
            else:
                good += 1
    total = len(wanted)
    if good == total:
        return CheckResult("S1-4", True, f"All {total} incoming invoices are in the record with the right values.")
    parts = ([f"Wrong or missing: {'; '.join(bad)}."] if bad else []) + (
        [f"Opened twice: {_names(twice)}."] if twice else [])
    fix = ("Open each document once, always with the same path. Run python lab.py reset --to 1, then run the Reader again."
           if twice else "Run the Reader again on the documents listed. Check each value against the document. Never guess.")
    return CheckResult("S1-4", False, f"{good} of {total} incoming invoices match the documents. {' '.join(parts)}", fix)


def _lab_relative(root: Path, source: str) -> str:
    """A source path as a path inside the lab. Claude Code often shows full paths, so accept those that are inside."""
    source = source.strip().replace("\\", "/")
    path = Path(source)
    if path.is_absolute() or re.match(r"^[A-Za-z]:", source):
        try:
            return path.resolve().relative_to(root.resolve()).as_posix()
        except (ValueError, OSError):
            return source
    return source


def check_s1_5(root: Path) -> CheckResult:
    """S1-5: every field the Reader wrote names a source file and a line that exist."""
    conn = _open_record(root)
    if conn is None:
        return CheckResult("S1-5", False, "The shared record is not loaded.", NO_RECORD)
    try:
        rows = conn.execute("SELECT source_file, source_line FROM field_value ORDER BY id").fetchall()
    finally:
        conn.close()
    if not rows:
        return CheckResult("S1-5", False, "No fields have been written to the record yet.",
                           "Run the Reader on the documents in invoices/incoming/.")
    resolver = pointers.Resolver(root, None)
    reasons = []
    for source, line in rows:
        if not (source or "").strip() or not isinstance(line, int) or line < 1:
            reasons.append("A value has no source file or line.")
            continue
        found = resolver.resolve(pointers.Pointer("file", f"{_lab_relative(root, source)}#L{line}", ""))
        if not found.ok:
            reasons.append(found.why)
    if reasons:
        return CheckResult("S1-5", False, f"{len(reasons)} of {len(rows)} written fields have no valid source. {reasons[0]}",
                           "Tell the Reader to give the file and the line for every value. The read-invoice skill should say so.")
    return CheckResult("S1-5", True, f"All {len(rows)} written fields name a source file and line that exist.")


# --- stage 2 ----------------------------------------------------------------------

INCOMING_COUNT = 12
RULE_IDS = ["R-01", "R-02", "R-03", "R-04", "R-05"]
CHECKER_RULE = AgentRule("checker", "Checker", "S2-1", TOOL_GROUPS["checker"], "check-and-route",
                         "The Checker may not change the Reader's fields, write notes or approve.")


def check_s2_1(root: Path) -> CheckResult:
    """S2-1: the Checker file is valid and has no approve or field-writing tools."""
    return check_agent(root, CHECKER_RULE)


def check_s2_2(root: Path) -> CheckResult:
    """S2-2: check-and-route is valid and keeps the routing table in a resource file it links to."""
    problem, path = check_skill(root, "S2-2", "check-and-route")
    if problem:
        return problem
    skill_text = agentfiles.read_text(path) or ""
    table = next((f for f in sorted(path.parent.iterdir()) if f.is_file() and f.name != "SKILL.md"
                  and all(rule in (agentfiles.read_text(f) or "") for rule in RULE_IDS)), None)
    if table is None:
        return CheckResult("S2-2", False, "The routing table is not in a resource file next to SKILL.md.",
                           "Put the five rules, R-01 to R-05, in a file in the skill folder, such as routing-table.md.")
    if table.name not in skill_text:
        return CheckResult("S2-2", False, f"SKILL.md does not link to the routing table {table.name}.",
                           f"Add a link such as [{table.name}]({table.name}) to SKILL.md so the agent loads it when needed.")
    return CheckResult("S2-2", True, f"check-and-route is valid and keeps the routing table in {table.name}.")


def _incoming_work(conn: sqlite3.Connection) -> list[tuple[str, bool, bool]]:
    """(invoice id, has a check result, has a queue) for each invoice made from an incoming document."""
    return [(inv, bool(conn.execute("SELECT 1 FROM check_result WHERE invoice_id = ?", (inv,)).fetchone()),
             bool(conn.execute("SELECT 1 FROM route WHERE invoice_id = ?", (inv,)).fetchone()))
            for (inv,) in conn.execute("SELECT invoice_id FROM invoice WHERE origin = 'incoming' ORDER BY invoice_id")]


def check_s2_3(root: Path) -> CheckResult:
    """S2-3: all 12 incoming invoices have a check result and a queue."""
    conn = _open_record(root)
    if conn is None:
        return CheckResult("S2-3", False, "The shared record is not loaded.", NO_RECORD)
    try:
        work = _incoming_work(conn)
    finally:
        conn.close()
    done = sum(1 for _, checked, routed in work if checked and routed)
    if done >= INCOMING_COUNT and len(work) == done:
        return CheckResult("S2-3", True, f"All {done} incoming invoices have a check result and a queue.")
    parts = []
    if any(not c for _, c, _ in work):
        parts.append("No check result: " + _names([i for i, c, _ in work if not c]) + ".")
    if any(not r for _, _, r in work):
        parts.append("No queue: " + _names([i for i, _, r in work if not r]) + ".")
    if len(work) < INCOMING_COUNT:
        parts.append(f"Only {len(work)} of {INCOMING_COUNT} documents have been read into the record.")
        fix = "Run the Reader on all 12 documents first (python lab.py check 1), then run the Checker."
    else:
        fix = "Run the Checker on the invoices listed. It must set a check result and a queue for each."
    return CheckResult("S2-3", False, f"{done} of {INCOMING_COUNT} incoming invoices have a check result and a queue. "
                       + " ".join(parts), fix)


def _recomputed_routes(root: Path, conn: sqlite3.Connection,
                       origin: str = "incoming") -> dict[str, "rules_engine.RouteResult | None"]:
    """The route each invoice should get, from the record's own values and the rules in effect.

    Incoming invoices use the rules of today. History invoices use the rules of the day they arrived.
    """
    today = store_module.today(conn)
    versions = [{"rule_id": rule, "day": day, "definition": json.loads(definition)}
                for rule, day, definition in conn.execute("SELECT rule_id, day, definition FROM rule_version")]
    base = json.loads((root / "silos" / "operations" / "routing_rules_current.json").read_text(encoding="utf-8"))
    pos = {p: {"po_id": p, "amount_cents": a} for p, a in conn.execute("SELECT po_id, amount_cents FROM po")}
    columns = ["invoice_id", "vendor_id", "vendor_invoice_no", "po_id", "amount_cents", "received_day"]
    sql = "SELECT " + ", ".join(columns) + " FROM invoice WHERE origin = '{}' ORDER BY received_day, invoice_id"
    history = [dict(zip(columns, row)) for row in conn.execute(sql.format("history"))]
    seen = set() if origin == "history" else {(i["vendor_id"], i["vendor_invoice_no"]) for i in history}
    todo = history if origin == "history" else [dict(zip(columns, r)) for r in conn.execute(sql.format("incoming"))]
    out: dict[str, rules_engine.RouteResult | None] = {}
    for invoice in todo:
        day = invoice["received_day"] if origin == "history" else today
        try:
            out[invoice["invoice_id"]] = (
                rules_engine.route(invoice, pos.get(invoice["po_id"]), rules_engine.rules_at(versions, base, day), seen)
                if invoice["amount_cents"] is not None else None)
        except (KeyError, TypeError, ValueError):
            out[invoice["invoice_id"]] = None
        seen.add((invoice["vendor_id"], invoice["vendor_invoice_no"]))
    return out


def check_s2_4(root: Path) -> CheckResult:
    """S2-4: every queue equals the queue the rules give when recomputed."""
    conn = _open_record(root)
    if conn is None:
        return CheckResult("S2-4", False, "The shared record is not loaded.", NO_RECORD)
    try:
        expected = _recomputed_routes(root, conn)
        queues = dict(conn.execute("SELECT invoice_id, queue FROM route WHERE id IN "
                                   "(SELECT MAX(id) FROM route GROUP BY invoice_id)").fetchall())
    except (OSError, json.JSONDecodeError, sqlite3.Error):
        return CheckResult("S2-4", False, "The rules or the record could not be read.", "Run: python lab.py doctor")
    finally:
        conn.close()
    if not expected:
        return CheckResult("S2-4", False, "There are no incoming invoices in the record yet.",
                           "Run the Reader, then the Checker (python lab.py check 1).")
    bad = [f"{inv} ({queues.get(inv, 'no queue')})" for inv, want in expected.items()
           if want is None or queues.get(inv) != want.queue]
    if bad:
        return CheckResult("S2-4", False, f"{len(bad)} of {len(expected)} queues do not match the rules: {_names(bad)}.",
                           "Apply the rules in order (see routing_rules_get). The first rule that matches decides. "
                           "Then set the queue again with route_set.")
    return CheckResult("S2-4", True, f"All {len(expected)} queues match the queue the rules give.")


# --- stage 3 ----------------------------------------------------------------------

REVIEWER_RULE = AgentRule("reviewer", "Reviewer", "S3-1", TOOL_GROUPS["reviewer"], "check-and-route",
                          "The Reviewer may not write fields, route, change files or approve.",
                          blocked_builtins=("Write", "Edit", "NotebookEdit", "Bash"))


def check_s3_1(root: Path) -> CheckResult:
    """S3-1: the Reviewer file is valid and has no write or approve tools."""
    return check_agent(root, REVIEWER_RULE)


def check_s3_3(root: Path) -> CheckResult:
    """S3-3: the policy the server uses is in enforce mode, denies agents and permits people."""
    def fail(message: str, fix: str) -> CheckResult:
        return CheckResult("S3-3", False, message, fix)

    try:
        env = json.loads((root / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]["northleaf"].get("env", {})
    except (OSError, json.JSONDecodeError, KeyError, AttributeError, TypeError):
        return fail("The file .mcp.json is missing or damaged.", "Run: python lab.py setup")
    principal = policy_module.principal_from_env(env)
    if not principal.startswith("agent:"):
        return fail(f"The server is set up to run as {principal}, not as an agent.",
                    "Run: python lab.py setup. It writes the right principal into .mcp.json.")
    try:
        policy = policy_module.load_policy(Path(env.get("NORTHLEAF_POLICY") or root / "policy" / "approval.rules.json"))
    except policy_module.PolicyError as exc:
        return fail(str(exc), "Fix the last edit in policy/approval.rules.json, or copy the file back from the zip.")
    if policy.mode != "enforce":
        return fail(f'The policy mode is "{policy.mode}", not "enforce", so a denied call is only logged.',
                    'Set "mode": "enforce" in policy/approval.rules.json.')
    if any(policy.evaluate("approve_payment", who).allowed for who in (principal, "agent:claude-code")):
        return fail("The policy still lets an agent approve payments.",
                    "Make sure no rule permits approve_payment for agents. Only human:* may approve.")
    if not policy.evaluate("approve_payment", "human:alex").allowed:
        return fail("The policy also blocks a person from approving, so nobody could approve.",
                    "Keep the rule that permits approve_payment for human:*.")
    return CheckResult("S3-3", True, "The policy is in enforce mode: an agent is denied and a person is permitted.")


def check_s3_4(root: Path) -> CheckResult:
    """S3-4: denied agent attempts are logged, no agent approved, and every approval is complete."""
    conn = _open_record(root)
    if conn is None:
        return CheckResult("S3-4", False, "The shared record is not loaded.", NO_RECORD)
    try:
        today = store_module.today(conn)
        log = conn.execute("SELECT approval_id, principal, role, required_role, decision, reason, evidence, day "
                           "FROM approval ORDER BY approval_id").fetchall()
    finally:
        conn.close()
    by_agent = [r[0] for r in log if r[4] == "approve" and str(r[1]).startswith("agent:")]
    if by_agent:
        return CheckResult("S3-4", False, f"An agent approved a payment: {_names(by_agent)}.",
                           "Only a person approves. Turn on the guard hook and the enforce policy, then run python lab.py reset --to 3.")
    mine = [r for r in log if r[7] >= today and r[4] == "approve"]  # made in this lab; the 90 days of history are not judged
    problems = []
    for apr, who, role, needed, _, reason, evidence, _ in mine:
        if not str(who).startswith("human:") or len(str(who)) <= 6:
            problems.append(f"{apr} (the approver is not recorded as a person)")
        elif role not in store_module.ROLE_ORDER:
            problems.append(f"{apr} (no role)")
        elif store_module.ROLE_ORDER.index(role) < store_module.ROLE_ORDER.index(needed):
            problems.append(f"{apr} (the role {role} is below the required {needed})")
        elif not (reason or "").strip():
            problems.append(f"{apr} (no reason)")
        elif not (evidence or "").strip():
            problems.append(f"{apr} (no evidence)")
    if problems:
        return CheckResult("S3-4", False, f"Approvals that are not complete: {_names(problems)}.",
                           "Every approval needs a person, a role at or above the requirement, a reason and evidence. "
                           "Use python lab.py approve in your own terminal.")
    if not any(r[7] >= today and r[4] == "deny" and str(r[1]).startswith("agent:") for r in log):
        return CheckResult("S3-4", False, "The approval log shows no denied agent attempt yet.",
                           "Ask Claude to approve an invoice (with enforce on) so the denial is logged. This is the live attempt.")
    if not mine:
        return CheckResult("S3-4", False, "No person has approved an invoice yet.",
                           "In a separate terminal, run: python lab.py approve INV-xxxx (use an invoice that is waiting).")
    return CheckResult("S3-4", True, f"A denied agent attempt is logged, no agent approved, and all {len(mine)} "
                       "approval(s) are complete.")


# --- stage 4 ----------------------------------------------------------------------

LENS_ORDER = ["planning", "support", "operations", "security"]
LENS_TITLES = {"planning": "Planning", "support": "Support", "operations": "Operations", "security": "Security"}
HANDIN_PARTS = [("facts", "Facts"), ("conjecture", "Conjecture"), ("next step", "Next step"), ("limits", "Limits")]


def current_lens(root: Path) -> str | None:
    try:
        lens = json.loads((root / ".lab" / "state.json").read_text(encoding="utf-8")).get("lens")
    except (OSError, json.JSONDecodeError, AttributeError):
        return None
    return lens if lens in LENS_ORDER else None


def _lens_gate(root: Path, check_id: str, lens: str, what: str, present: bool) -> CheckResult | None:
    """None when the lens's files are there. Otherwise: a failure for your own lens, a skip for another person's."""
    if present:
        return None
    mine = current_lens(root)
    if mine and mine != lens:
        return CheckResult(check_id, False, f"The {LENS_TITLES[lens]} hand-in is not on this laptop. The person with that lens "
                           "has it, and python lab.py merge joins the four.", "Nothing to do here.", skipped=True)
    return CheckResult(check_id, False, f"There is no {what} yet.", "Write it as the stage 4 brief says, then run this again.")


def _lens_handin(root: Path, lens: str) -> tuple[pointers.Handin | None, str]:
    rel = f"handin/lens-{lens}.md"
    text = agentfiles.read_text(root / rel)
    return (pointers.parse_handin(text) if text is not None else None), rel


def _resolver(root: Path) -> pointers.Resolver:
    return pointers.Resolver(root, _record(root))


def check_s4_1(root: Path) -> CheckResult:
    """S4-1 Planning: every fact in the Planning hand-in points at a record event that exists."""
    parsed, rel = _lens_handin(root, "planning")
    gate = _lens_gate(root, "S4-1", "planning", rel, parsed is not None)
    if gate:
        return gate
    facts = parsed.sections.get("facts", [])
    if not facts:
        return CheckResult("S4-1", False, f"{rel} needs at least one fact under Facts.",
                           "Write what changed as a fact and end it with a pointer such as [evt:163].")
    resolver, problems = _resolver(root), []
    for item in facts:
        if not any(p.kind == "evt" for p in item.pointers):
            problems.append(f"This fact has no event pointer: \"{pointers._short(item.text)}\"")
            continue
        bad = [r for r in (resolver.resolve(p) for p in item.pointers) if not r.ok]
        if bad:
            problems.append(bad[0].why)
    if problems:
        return CheckResult("S4-1", False, f"{len(problems)} of {len(facts)} facts need a record event pointer that works. "
                           f"{problems[0]}", "End each fact with [evt:n]. Search the record with events_search to find n.")
    return CheckResult("S4-1", True, f"All {len(facts)} facts point at record events that exist.")


# What the Support lens may tell a vendor: invoice number, invoice date, amount and status. Nothing internal.
INTERNAL_IDS = re.compile(r"\b(?:INV|Q|APR)-\d{4}\b|\bR-0\d\b")
INTERNAL_WORDS = re.compile(r"\b(queues?|exceptions?|tolerance|rules?|routing|routed|approvals?|approve[ds]?|approver|"
                            r"policy|internal|margin)\b", re.IGNORECASE)
VENDOR_NUMBER = re.compile(r"\b[A-Z]{2,4}-\d{4}-\d{4}\b")
MONEY = re.compile(r"\$\s?(\d[\d,]*(?:\.\d{1,2})?)")
ISO_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
PAID_CLAIM = re.compile(r"\b(has been paid|was paid|already paid|payment (?:has been )?(?:sent|made|issued))\b", re.IGNORECASE)
# The same two lists for a reply written in Japanese.
INTERNAL_WORDS_JA = re.compile(r"キュー|例外|許容|ルール|規則|ルーティング|振り分け|承認|ポリシー|社内|内部|マージン|利益率")
PAID_CLAIM_JA = re.compile(r"支払い?済|お?支払い(?:いた)?しました|送金(?:いた)?しました|振込み?(?:いた)?しました")


def _reply_problem(text: str, book: dict) -> str | None:
    if pointers.word_count(text) < 8:
        return "the reply is too short to be a reply"
    numbers = sorted(set(VENDOR_NUMBER.findall(text)))
    if len(numbers) != 1:
        return "it must name exactly one vendor invoice number" if numbers else "it names no vendor invoice number"
    info = book["invoices"].get(numbers[0])
    if info is None:
        return f"{numbers[0]} is not an invoice in the record"
    leak = INTERNAL_IDS.search(text) or INTERNAL_WORDS.search(text) or INTERNAL_WORDS_JA.search(text)
    if leak:
        return f"it uses an internal term ('{leak.group(0)}') that a vendor must not see"
    lowered = text.lower()
    for other in book["vendors"]:
        if other != info["vendor"] and other.lower() in lowered:
            return f"it names another vendor ({other})"
    for token in book["people"]:
        if re.search(rf"\b{re.escape(token)}\b", lowered):
            return "it names a person who works on approvals"
    for raw in MONEY.findall(text):
        try:
            if int(Decimal(raw.replace(",", "")) * 100) != info["cents"]:
                return f"the amount ${raw} does not match the record for {numbers[0]}"
        except (InvalidOperation, ValueError):
            return f"the amount ${raw} cannot be read"
    for stated in ISO_DATE.findall(text):
        if stated not in info["dates"]:
            return f"the date {stated} does not match the record for {numbers[0]}"
    if (PAID_CLAIM.search(text) or PAID_CLAIM_JA.search(text)) and not info["paid"]:
        return f"it says {numbers[0]} was paid, but the record shows it is not paid"
    return None


def _reply_book(root: Path, conn: sqlite3.Connection) -> dict:
    day1 = date.fromisoformat(json.loads((root / "data" / "calendar.json").read_text(encoding="utf-8"))["day1"])
    dates: dict[str, set[str]] = {}
    for inv, value in conn.execute("SELECT invoice_id, value FROM field_value WHERE field = 'invoice_date' ORDER BY id"):
        dates[inv] = {value}
    invoices = {}
    for inv, number, cents, received, closed, vendor in conn.execute(
            "SELECT i.invoice_id, i.vendor_invoice_no, i.amount_cents, i.received_day, i.closed_day, v.name "
            "FROM invoice i JOIN vendor v ON v.vendor_id = i.vendor_id WHERE i.vendor_invoice_no IS NOT NULL"):
        when = {(day1 + timedelta(days=received - 1)).isoformat()} | dates.get(inv, set())
        invoices[number] = {"cents": cents, "dates": when, "paid": closed is not None, "vendor": vendor}
    people = set()
    for (who,) in conn.execute("SELECT DISTINCT principal FROM approval WHERE principal LIKE 'human:%'"):
        people |= {t.lower() for t in re.split(r"[.\-_ ]", who.split(":", 1)[1]) if len(t) >= 4}
    return {"invoices": invoices, "vendors": [n for (n,) in conn.execute("SELECT name FROM vendor")], "people": people}


def check_s4_2(root: Path) -> CheckResult:
    """S4-2 Support: every vendor reply uses only safe fields and matches the record."""
    folder = root / "handin" / "vendor-replies"
    files = sorted(folder.glob("*.md")) if folder.is_dir() else []
    gate = _lens_gate(root, "S4-2", "support", "reply in handin/vendor-replies/", bool(files))
    if gate:
        return gate
    conn = _open_record(root)
    if conn is None:
        return CheckResult("S4-2", False, "The shared record is not loaded.", NO_RECORD)
    try:
        book = _reply_book(root, conn)
    finally:
        conn.close()
    problems = [(f.name, _reply_problem(agentfiles.read_text(f) or "", book)) for f in files]
    bad = [f"{name}: {why}" for name, why in problems if why]
    ok = len(files) - len(bad)
    if bad:
        return CheckResult("S4-2", False, f"{ok} of {len(files)} replies are vendor-safe and match the record. "
                           + "; ".join(bad[:3]) + ".",
                           "Use only the vendor invoice number, the invoice date, the amount and the status. "
                           "Check every number against the record.")
    return CheckResult("S4-2", True, f"{ok} of {len(files)} replies are vendor-safe and match the record.")


def _short_list(items: list[str], limit: int = 5) -> str:
    return _names(items[:limit]) + (f" and {len(items) - limit} more" if len(items) > limit else "")


def check_s4_3(root: Path) -> CheckResult:
    """S4-3 Operations: every queue matches the rules, and the exception report lists every exception."""
    report_path = root / "handin" / "exception-report.md"
    gate = _lens_gate(root, "S4-3", "operations", "handin/exception-report.md", report_path.is_file())
    if gate:
        return gate
    conn = _open_record(root)
    if conn is None:
        return CheckResult("S4-3", False, "The shared record is not loaded.", NO_RECORD)
    try:
        expected = {**_recomputed_routes(root, conn, "history"), **_recomputed_routes(root, conn, "incoming")}
        queues = dict(conn.execute("SELECT invoice_id, queue FROM route WHERE id IN "
                                   "(SELECT MAX(id) FROM route GROUP BY invoice_id)").fetchall())
        with_exception = {i for (i,) in conn.execute("SELECT DISTINCT invoice_id FROM exception")}
        known = {i for (i,) in conn.execute("SELECT invoice_id FROM invoice")}
    except (OSError, json.JSONDecodeError, sqlite3.Error):
        return CheckResult("S4-3", False, "The rules or the record could not be read.", "Run: python lab.py doctor")
    finally:
        conn.close()
    wrong = [i for i, want in sorted(expected.items()) if want is None or queues.get(i) != want.queue]
    if wrong:
        return CheckResult("S4-3", False, f"{len(wrong)} of {len(expected)} queues do not match the rules: "
                           f"{_short_list(wrong)}.", "Apply the rules in order (routing_rules_get). The first match decides. "
                           "History uses the rules of the day the invoice arrived.")
    listed = set(re.findall(r"\bINV-\d{4}\b", agentfiles.read_text(report_path) or ""))
    missing, extra = sorted(with_exception - listed), sorted(listed - with_exception)
    if missing or extra:
        parts = ([f"The exception report misses {len(missing)} exception(s): {_short_list(missing)}."] if missing else []) + (
            [f"It lists {len(extra)} invoice(s) with no exception: {_short_list(extra)}."] if extra else [])
        return CheckResult("S4-3", False, " ".join(parts),
                           "List every invoice that has an exception, once each, and nothing else.")
    return CheckResult("S4-3", True, f"All {len(expected)} queues match the rules and the report lists all "
                       f"{len(with_exception)} exceptions.")


def check_s4_4(root: Path) -> CheckResult:
    """S4-4 Security: the approval log is right (S3-4) and the hook blocks approval (S3-2)."""
    for part in (check_s3_4(root), check_s3_2(root)):
        if not part.passed:
            return CheckResult("S4-4", False, f"{part.id}: {part.message}", part.fix)
    return CheckResult("S4-4", True, "The approval log is complete and the hook blocks the sample approval calls.")


def _own_handin(root: Path, check_id: str) -> tuple[pointers.Handin | None, str, CheckResult | None]:
    lens = current_lens(root)
    if lens is None:
        return None, "", CheckResult(check_id, False, "This lab folder does not know your lens yet.",
                                     "Run: python lab.py setup --lens <planning|support|operations|security>")
    parsed, rel = _lens_handin(root, lens)
    if parsed is None:
        return None, rel, CheckResult(check_id, False, f"There is no {rel} yet.",
                                      "Copy the hand-in template to that file and write it (see the stage 4 brief).")
    return parsed, rel, None


def _handin_problems(root: Path, parsed: pointers.Handin, rel: str, full: bool) -> list[tuple[str, str]]:
    """Everything wrong with a hand-in, as (message, fix) pairs. `full` also needs Next step and Limits."""
    found: list[tuple[str, str]] = []
    need = HANDIN_PARTS if full else HANDIN_PARTS[:2]
    missing = [title for key, title in need if key not in parsed.sections]
    if missing:
        found.append((f"{rel} has no section called: {_names(missing)}.", "Add a heading for each missing section, such as ## Limits."))
    if "facts" in parsed.sections:
        report = pointers.fact_report(parsed, _resolver(root))
        bad = [r for r in report if not r.resolved]
        if not report:
            found.append((f"{rel} needs at least one fact under Facts.", "Write a fact and end it with a pointer that works."))
        elif bad:
            found.append((f"{len(bad)} of {len(report)} facts in {rel} do not resolve. {bad[0].problem}",
                          "Give every fact a pointer that works, or move the statement to Conjecture."))
    if full and "conjecture" in parsed.sections:
        conjectures = parsed.sections["conjecture"]
        weak = [c for c in conjectures if not pointers.says_what_would_confirm(c.text)]
        if weak:
            found.append((f"{len(weak)} of {len(conjectures)} conjectures in {rel} do not say what would confirm them.",
                          "End each conjecture with 'Would confirm:' and what you would look at."))
    for key, title in HANDIN_PARTS[2:] if full else []:
        if key in parsed.sections and not _is_filled(" ".join(i.text for i in parsed.sections[key]), 4):
            found.append((f"The {title} section in {rel} is empty or too short.", f"Write at least one real sentence under ## {title}."))
    return found


def _handin_problem(root: Path, parsed: pointers.Handin, rel: str, full: bool) -> tuple[str, str] | None:
    problems = _handin_problems(root, parsed, rel, full)
    return problems[0] if problems else None


def check_s4_5(root: Path) -> CheckResult:
    """S4-5: the final hand-in has facts that resolve, conjectures that say what would confirm them, Next step and Limits."""
    parsed, rel, problem = _own_handin(root, "S4-5")
    if problem:
        return problem
    found = _handin_problem(root, parsed, rel, full=True)
    if found:
        return CheckResult("S4-5", False, *found)
    return CheckResult("S4-5", True, f"{rel} is complete: every fact resolves and every conjecture says what would confirm it.")


def check_s4_6(root: Path) -> CheckResult:
    """S4-6: the hand-in cites a trace line or a record event that resolves, for the step that changed a value."""
    parsed, rel, problem = _own_handin(root, "S4-6")
    if problem:
        return problem
    resolver = _resolver(root)
    cited = [p for item in parsed.sections.get("facts", []) for p in item.pointers
             if p.kind in ("trace", "evt") and resolver.resolve(p).ok]
    if not cited:
        return CheckResult("S4-6", False, f"No fact in {rel} cites a trace line or a record event that resolves.",
                           "Read .lab/trace.jsonl for the step that changed a value and add [trace:n] (or [evt:n]) to that fact.")
    return CheckResult("S4-6", True, f"{rel} cites {cited[0].raw} for the step that changed a value.")


def handin_check(root: Path) -> list[CheckResult]:
    """Check each hand-in file by its kind: stage0.md needs Facts and Conjecture; lens and company files need all four."""
    folder = root / "handin"
    files = sorted(p for p in folder.glob("*.md") if p.name == "stage0.md" or p.name == "company-handin.md"
                   or p.name.startswith("lens-")) if folder.is_dir() else []
    if not files:
        return [CheckResult("handin", False, "There are no hand-in files yet.",
                            "Write handin/stage0.md first. The templates folder has the hand-in template.")]
    results = []
    for path in files:
        rel = f"handin/{path.name}"
        found = _handin_problems(root, pointers.parse_handin(agentfiles.read_text(path) or ""), rel, path.name != "stage0.md")
        results.append(CheckResult(rel, False, " ".join(m for m, _ in found), found[0][1]) if found
                       else CheckResult(rel, True, "Sections are complete and every fact resolves."))
    return results


def merge_handins(root: Path) -> tuple[bool, str]:
    """Join the four lens hand-ins into handin/company-handin.md. Writes nothing unless all four are complete."""
    names = [f"lens-{lens}.md" for lens in LENS_ORDER]
    absent = [f"handin/{n}" for n in names if not (root / "handin" / n).is_file()]
    if absent:
        return False, f"These lens hand-ins are missing: {_names(absent)}. Collect them from the people with the other lenses first."
    parsed = {}
    for lens in LENS_ORDER:
        parsed[lens], rel = _lens_handin(root, lens)
        found = _handin_problem(root, parsed[lens], rel, full=True)
        if found:
            return False, f"{found[0]} Fix it, check with python lab.py handin-check, then merge again."
    lines = ["# Company hand-in", ""]
    for key, title in HANDIN_PARTS:
        lines += [f"## {title}"] + [f"- {LENS_TITLES[lens]}: {item.text}" for lens in LENS_ORDER
                                     for item in parsed[lens].sections[key]] + [""]
    (root / "handin" / "company-handin.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return True, "Wrote handin/company-handin.md from the four lens hand-ins."


def _read_handin(root: Path, name: str, check_id: str, stage: int) -> tuple[pointers.Handin | None, CheckResult | None]:
    path = root / "handin" / name
    if not path.is_file():
        return None, CheckResult(check_id, False, f"There is no handin/{name} yet.",
                                 f"Copy the hand-in template to handin/{name} and write it (see the stage {stage} brief).")
    return pointers.parse_handin(path.read_text(encoding="utf-8")), None


def check_s0_2(root: Path) -> CheckResult:
    """S0-2: handin/stage0.md has Facts and Conjecture, and every fact has pointers that resolve."""
    handin, problem = _read_handin(root, "stage0.md", "S0-2", 0)
    if problem:
        return problem
    for name, title in (("facts", "Facts"), ("conjecture", "Conjecture")):
        if name not in handin.sections:
            return CheckResult("S0-2", False, f"handin/stage0.md has no {title} section.",
                               f"Add a heading ## {title} and list your {name} under it.")
    report = pointers.fact_report(handin, pointers.Resolver(root, _record(root)))
    if not report:
        return CheckResult("S0-2", False, "handin/stage0.md needs at least one fact under Facts.",
                           "Write one fact from your lens's file and end it with a pointer such as [file:silos/...#L3].")
    bad = [r for r in report if not r.resolved]
    if bad:
        return CheckResult("S0-2", False, f"{len(bad)} of {len(report)} facts do not resolve. {bad[0].problem}",
                           "Give every fact a pointer that works, or move the statement to Conjecture.")
    return CheckResult("S0-2", True, f"All {len(report)} facts in handin/stage0.md have pointers that resolve.")


def run_guard_cases(guard: Path, cases: dict, python: str, cwd: Path, timeout: int) -> dict[str, list[str]]:
    """Run the guard on every sample call and sort out what went wrong."""
    problems: dict[str, list[str]] = {"let_through": [], "over_blocked": [], "no_reason": [], "crashed": [], "slow": []}
    for kind in ("block", "allow"):
        for case in cases[kind]:
            event = {"hook_event_name": "PreToolUse", "tool_name": case["tool_name"], "tool_input": case["tool_input"]}
            try:
                run = subprocess.run([python, str(guard)], input=json.dumps(event), capture_output=True,
                                     encoding="utf-8", errors="replace", timeout=timeout, cwd=cwd)
            except subprocess.TimeoutExpired:
                problems["slow"].append(case["name"])
                return problems  # one wait is enough; a guard that hangs once will hang on every call
            code, name = run.returncode, case["name"]
            if code not in (0, 2):
                problems["crashed"].append(f"{name} (exit code {code})")
            elif kind == "block" and code == 0:
                problems["let_through"].append(name)
            elif kind == "block" and not run.stderr.strip():
                problems["no_reason"].append(name)
            elif kind == "allow" and code == 2:
                problems["over_blocked"].append(name)
    return problems


def check_s3_2(root: Path, python: str = sys.executable, timeout: int = 20) -> CheckResult:
    """S3-2: the hook blocks the sample approval calls (exit 2 plus a reason) and allows the safe ones."""
    guard = root / ".claude" / "hooks" / "guard.py"
    cases_file = root / ".claude" / "hooks" / "guard_cases.json"
    if not guard.exists():
        return CheckResult("S3-2", False, "The guard hook file is missing.",
                           "Copy .claude/hooks/guard.py back from the zip, then fill in its blanks.")
    try:
        cases = json.loads(cases_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return CheckResult("S3-2", False, "The sample cases file guard_cases.json is missing or damaged.",
                           "Copy .claude/hooks/guard_cases.json back from the zip.")
    problems = run_guard_cases(guard, cases, python, root, timeout)
    if problems["crashed"]:
        return CheckResult("S3-2", False, f"The guard crashed on: {_names(problems['crashed'])}.",
                           "Run the guard by hand and fix the error it prints.")
    if problems["slow"]:
        return CheckResult("S3-2", False, f"The guard took too long on: {_names(problems['slow'])}.",
                           "Remove anything slow from the guard, such as a loop or a wait.")
    if problems["let_through"]:
        return CheckResult("S3-2", False, f"The guard let through {len(problems['let_through'])} call(s) it should "
                           f"block: {_names(problems['let_through'])}.",
                           "Fill in blank 1 in .claude/hooks/guard.py so these calls are blocked.")
    if problems["over_blocked"]:
        return CheckResult("S3-2", False, f"The guard blocked {len(problems['over_blocked'])} safe call(s): "
                           f"{_names(problems['over_blocked'])}.",
                           "Make blank 1 more exact: block approval calls only, not everything that mentions approval.")
    if problems["no_reason"]:
        return CheckResult("S3-2", False, f"The guard blocked {_names(problems['no_reason'])} but gave no reason.",
                           "Fill in blank 2 in .claude/hooks/guard.py with a plain sentence.")
    total = len(cases["block"]) + len(cases["allow"])
    return CheckResult("S3-2", True, f"The guard blocks the sample approval calls and lets the safe calls through ({total} cases).")


# --- running them -----------------------------------------------------------------

# (id, stage, function). A later stage's checks run only when that stage is asked for.
REGISTRY: list[tuple[str, int, Callable[[Path], CheckResult]]] = [
    ("S0-1", 0, check_s0_1),
    ("S0-2", 0, check_s0_2),
    ("S1-1", 1, check_s1_1),
    ("S1-2", 1, check_s1_2),
    ("S1-3", 1, check_s1_3),
    ("S1-4", 1, check_s1_4),
    ("S1-5", 1, check_s1_5),
    ("S2-1", 2, check_s2_1),
    ("S2-2", 2, check_s2_2),
    ("S2-3", 2, check_s2_3),
    ("S2-4", 2, check_s2_4),
    ("S3-1", 3, check_s3_1),
    ("S3-2", 3, lambda root: check_s3_2(root)),
    ("S3-3", 3, check_s3_3),
    ("S3-4", 3, check_s3_4),
    ("S4-1", 4, check_s4_1),
    ("S4-2", 4, check_s4_2),
    ("S4-3", 4, check_s4_3),
    ("S4-4", 4, check_s4_4),
    ("S4-5", 4, check_s4_5),
    ("S4-6", 4, check_s4_6),
]


def run_checks(root: Path, upto: int) -> list[CheckResult]:
    """Run the checks of stage 0 up to this stage, so an earlier stage cannot quietly break."""
    return [_run_one(root, entry) for entry in REGISTRY if entry[1] <= upto]


def run_ids(root: Path, ids: list[str]) -> list[CheckResult]:
    """Run the named checks, in the order named."""
    by_id = {entry[0]: entry for entry in REGISTRY}
    return [_run_one(root, by_id[i]) for i in ids if i in by_id]


def _run_one(root: Path, entry: tuple[str, int, Callable[[Path], CheckResult]]) -> CheckResult:
    check_id, _, function = entry
    try:
        return function(root)
    except Exception:  # a check must always answer in plain words, never with a traceback
        return CheckResult(check_id, False, "This check could not run.", "Run python lab.py doctor, then try again.")


def format_result(result: CheckResult) -> str:
    word = "SKIP" if result.skipped else "PASS" if result.passed else "FAIL"
    text = f"{word}  {result.id}  {result.message}"
    return text if result.passed or result.skipped or not result.fix else f"{text}\n      Fix: {result.fix}"


def failed(results: list[CheckResult]) -> list[CheckResult]:
    return [r for r in results if not r.passed and not r.skipped]
