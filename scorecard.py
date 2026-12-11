"""The scorecard (python lab.py score) and the lens tests (python lab.py eval).

Every number comes from the trace and the hand-in files. Nothing is invented.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

import agentfiles
import checks
import pointers

SILO = re.compile(r"silos[/\\](planning|support|operations|security)\b")
LENS_TEST = {"planning": "S4-1", "support": "S4-2", "operations": "S4-3", "security": "S4-4"}
RECORD_TOOLS = "mcp__northleaf__"
SHARED_RECORD = "the shared record"


@dataclass(frozen=True)
class Score:
    systems: int
    system_names: list[str]
    handoffs: int
    facts_resolved: int
    facts_total: int
    lens: str | None
    lens_test: str


def _systems_opened(root: Path) -> list[str]:
    """Distinct data sources in the trace: each silo folder that was touched, and the shared record."""
    found: set[str] = set()
    text = agentfiles.read_text(root / ".lab" / "trace.jsonl") or ""
    for line in text.splitlines():
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(entry, dict):
            continue
        if str(entry.get("tool", "")).startswith(RECORD_TOOLS):
            found.add(SHARED_RECORD)
        found.update(m.group(1) for m in SILO.finditer(str(entry.get("summary", ""))))
    return sorted(found)


def _handoffs(root: Path) -> int:
    text = re.sub(r"<!--.*?-->", "", agentfiles.read_text(root / "handin" / "handoffs.md") or "", flags=re.DOTALL)
    return sum(1 for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#"))


def _facts(root: Path) -> tuple[int, int]:
    """(facts whose pointers all resolve, all facts) in stage0.md and the lens hand-ins. The merged file would count twice."""
    folder = root / "handin"
    files = sorted(p for p in folder.glob("*.md") if p.name == "stage0.md" or p.name.startswith("lens-")) if folder.is_dir() else []
    resolver = pointers.Resolver(root, root / ".lab" / "record.db")
    report = [r for f in files for r in pointers.fact_report(pointers.parse_handin(agentfiles.read_text(f) or ""), resolver)]
    return sum(1 for r in report if r.resolved), len(report)


def _lens_test(root: Path, lens: str | None) -> str:
    if lens is None:
        return "unknown - run: python lab.py setup --lens <planning|support|operations|security>"
    result = checks.run_ids(root, [LENS_TEST[lens]])[0]
    return "pass" if result.passed else "fail - " + result.message[:100]


def compute_score(root: Path) -> Score:
    names = _systems_opened(root)
    resolved, total = _facts(root)
    lens = checks.current_lens(root)
    return Score(len(names), names, _handoffs(root), resolved, total, lens, _lens_test(root, lens))


def baseline_of(score: Score) -> dict:
    return {"systems": score.systems, "handoffs": score.handoffs, "facts_resolved": score.facts_resolved,
            "facts_total": score.facts_total}


def load_baseline(root: Path) -> dict | None:
    try:
        data = json.loads((root / ".lab" / "score_baseline.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    keys = ("systems", "handoffs", "facts_resolved", "facts_total")
    return data if isinstance(data, dict) and all(isinstance(data.get(k), int) for k in keys) else None


def save_baseline(root: Path, score: Score) -> None:
    path = root / ".lab" / "score_baseline.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(baseline_of(score), sort_keys=True) + "\n", encoding="utf-8", newline="\n")


def format_score(score: Score, baseline: dict | None = None) -> str:
    """Four plain lines. When a first score was saved, a count that has changed also shows where it started."""
    b = baseline
    systems_note = f" (first score: {b['systems']})" if b and b["systems"] != score.systems else ""
    handoffs_note = f" (first score: {b['handoffs']})" if b and b["handoffs"] != score.handoffs else ""
    facts_changed = b and (b["facts_resolved"], b["facts_total"]) != (score.facts_resolved, score.facts_total)
    facts_note = f" (first score: {b['facts_resolved']} of {b['facts_total']})" if facts_changed else ""
    where = f" ({', '.join(score.system_names)})" if score.system_names else ""
    if score.facts_total:
        share = f"{score.facts_resolved} of {score.facts_total} facts ({round(100 * score.facts_resolved / score.facts_total)}%)"
    else:
        share = "no facts yet"
    return "\n".join([
        "Scorecard so far",
        f"  a) Systems or copies opened: {score.systems}{where}{systems_note}",
        f"  b) Hand-offs needed: {score.handoffs}{handoffs_note}",
        f"  c) Answers with evidence: {share}{facts_note}",
        f"  d) Lens test ({score.lens or 'not chosen'}): {score.lens_test}",
    ])


def eval_checks(root: Path, which: str) -> list[checks.CheckResult]:
    """The earlier stages again (so nothing broke), then the lens test, or all four with `all`."""
    lenses = list(LENS_TEST) if which == "all" else [which]
    return checks.run_checks(root, 3) + checks.run_ids(root, [LENS_TEST[lens] for lens in lenses])
