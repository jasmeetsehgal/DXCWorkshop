#!/usr/bin/env python3
"""The Northleaf lab command.

Run:  python lab.py <command>      (python lab.py --help lists them)

The only things you must run are the commands in the README. This file works on
Windows and macOS and uses only the standard library, except `doctor`, which
starts the lab server with the lab's own environment.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LENSES = ["planning", "support", "operations", "security"]
MIN_PYTHON = (3, 10)
SERVER_NAME = "northleaf"
# (event, hook file): the hooks that setup registers when the file exists.
HOOKS = [("PostToolUse", "trace.py"), ("PreToolUse", "guard.py")]


class SetupError(Exception):
    """A problem with setup, written as a plain sentence that says what to do next."""


@dataclass
class Check:
    status: str  # PASS, FAIL or NOTE
    message: str
    fix: str = ""

    def line(self) -> str:
        text = f"{self.status}  {self.message}"
        return text + (f"\n      Fix: {self.fix}" if self.fix else "")


def say(text: str = "") -> None:
    sys.stdout.write(text + "\n")


def use_utf8_output() -> None:
    """When a program reads the output (Claude Code does), write UTF-8 so Japanese text never stops a command."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and not stream.isatty():
            stream.reconfigure(encoding="utf-8", errors="replace")


# --- finding Python and building the environment -----------------------------

def python_version_of(exe: str) -> tuple[int, int] | None:
    try:
        out = subprocess.run([exe, "-c", "import sys; print(sys.version_info[0], sys.version_info[1])"],
                             capture_output=True, text=True, timeout=20)
        major, minor = out.stdout.split()[:2]
        return int(major), int(minor)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def find_python(candidates: list[str], probe=python_version_of) -> str:
    for exe in candidates:
        version = probe(exe)
        if version and tuple(version) >= MIN_PYTHON:
            return exe
    raise SetupError(
        "I could not find Python 3.10 or newer on this computer. "
        "Windows: install it from python.org/downloads and tick 'Add python.exe to PATH'. "
        "Mac: run 'brew install python' or use the installer from python.org. "
        "Then run this command again.")


def python_candidates() -> list[str]:
    found = [sys.executable]
    for name in ("python3.13", "python3.12", "python3.11", "python3.10", "python3", "python"):
        path = shutil.which(name)
        if path:
            found.append(path)
    if os.name == "nt":
        try:
            listing = subprocess.run(["py", "-0p"], capture_output=True, text=True, timeout=20).stdout
            found += [part for line in listing.splitlines() for part in line.split() if part.lower().endswith("python.exe")]
        except (OSError, subprocess.SubprocessError):
            pass
    seen, unique = set(), []
    for exe in found:
        key = os.path.normcase(os.path.abspath(exe))
        if key not in seen:
            seen.add(key)
            unique.append(exe)
    return unique


def venv_python(root: Path) -> Path:
    # Never resolve() this path: on a Mac it is a link to the base Python, and the
    # lab's packages would be lost.
    return root / ".venv" / ("Scripts" if os.name == "nt" else "bin") / ("python.exe" if os.name == "nt" else "python")


def run_quiet(args: list[str], timeout: int = 900) -> subprocess.CompletedProcess:
    """Run a command and never raise: a command that cannot start is a failed result."""
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return subprocess.CompletedProcess(args, 127, "", f"could not run {args[0]}: {exc}")


def last_line(text: str) -> str:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return lines[-1] if lines else "no details"


def ensure_venv(root: Path, base_python: str) -> Path:
    vpy = venv_python(root)
    if vpy.exists() and python_version_of(str(vpy)):
        return vpy
    result = run_quiet([base_python, "-m", "venv", str(root / ".venv")])
    if result.returncode != 0 or not vpy.exists():
        raise SetupError("I could not create the lab's Python environment "
                         f"({last_line(result.stderr)}). Make sure there is free disk space and try again.")
    return vpy


def install_requirements(root: Path, vpy: Path) -> None:
    if run_quiet([str(vpy), "-c", "import mcp"], 60).returncode == 0:
        return
    args = [str(vpy), "-m", "pip", "install", "--disable-pip-version-check", "--quiet"]
    wheels = root / "wheels"
    if wheels.is_dir():
        args += ["--no-index", "--find-links", str(wheels)]
    result = run_quiet(args + ["-r", str(root / "requirements.txt")])
    if result.returncode != 0:
        raise SetupError(f"I could not install the mcp package ({last_line(result.stderr)}). "
                         "If your network blocks the package index, ask an organizer for the wheels folder, "
                         "put it next to lab.py and run setup again.")


# --- the files setup writes --------------------------------------------------

def posix(path: Path) -> str:
    return Path(os.path.abspath(path)).as_posix()


def write_mcp_json(root: Path, py: Path) -> Path:
    config = {"mcpServers": {SERVER_NAME: {
        "command": posix(py),
        "args": [posix(root / "server" / "northleaf_server.py")],
        "env": {"NORTHLEAF_PRINCIPAL": "agent:claude-code",
                "NORTHLEAF_DB": posix(root / ".lab" / "record.db"),
                "NORTHLEAF_POLICY": posix(root / "policy" / "approval.rules.json")},
    }}}
    path = root / ".mcp.json"
    path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    return path


def read_settings(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        raise SetupError(f"{path} is not valid JSON, so I left it alone. "
                         "Fix it (or move it away) and run setup again.") from None
    return data if isinstance(data, dict) else {}


def same_file(a: str, b: Path) -> bool:
    """True when two paths are the same file, even if one is a short, linked or differently cased spelling."""
    try:
        return os.path.samefile(a, b)
    except OSError:
        return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(str(b)))


def _without_script(group: dict, script: Path) -> dict:
    """The group without any hook that runs this script. Other people's hooks stay."""
    kept = [h for h in group.get("hooks", []) if not (h.get("args") and same_file(str(h["args"][0]), script))]
    return {**group, "hooks": kept}


def write_settings(root: Path, py: Path) -> Path:
    path = root / ".claude" / "settings.json"
    data = read_settings(path)
    servers = data.setdefault("enabledMcpjsonServers", [])
    if SERVER_NAME not in servers:
        servers.append(SERVER_NAME)
    hooks = data.setdefault("hooks", {})
    for event, name in HOOKS:
        script = root / ".claude" / "hooks" / name
        if not script.exists():
            continue
        handler = {"type": "command", "command": posix(py), "args": [posix(script)]}
        # Drop every earlier entry for this same file, however its path was spelled, then add one.
        groups = [g for g in (_without_script(group, script) for group in hooks.get(event, [])) if g.get("hooks")]
        groups.append({"matcher": "*", "hooks": [handler]})
        hooks[event] = groups
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return path


def save_lens(root: Path, lens: str) -> None:
    if lens not in LENSES:
        raise SetupError(f"Choose a lens: {', '.join(LENSES)}.")
    state = root / ".lab" / "state.json"
    state.parent.mkdir(parents=True, exist_ok=True)
    state.write_text(json.dumps({"lens": lens}) + "\n", encoding="utf-8")


def load_lens(root: Path) -> str | None:
    try:
        return json.loads((root / ".lab" / "state.json").read_text(encoding="utf-8")).get("lens")
    except (OSError, json.JSONDecodeError):
        return None


# --- doctor -----------------------------------------------------------------

def check_python(root: Path) -> Check:
    version = python_version_of(str(venv_python(root))) if venv_python(root).exists() else None
    if version and version >= MIN_PYTHON:
        return Check("PASS", f"Python {version[0]}.{version[1]} in the lab's own environment")
    return Check("FAIL", "The lab's Python environment is not set up yet", "Run: python lab.py setup --lens <your lens>")


def check_files(root: Path) -> Check:
    try:
        server = json.loads((root / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"][SERVER_NAME]
        paths = [server["command"], *server["args"], server["env"]["NORTHLEAF_POLICY"]]
    except (OSError, KeyError, json.JSONDecodeError):
        return Check("FAIL", "The setup files are missing", "Run: python lab.py setup --lens <your lens>")
    missing = [p for p in paths if not Path(p).exists()]
    if missing:
        return Check("FAIL", "The setup files point at something that is not there",
                     "If you moved this folder, run: python lab.py setup --lens <your lens>")
    return Check("PASS", "The setup files are in place and every path in them exists")


def check_mcp_import(root: Path) -> Check:
    vpy = venv_python(root)
    if vpy.exists() and run_quiet([str(vpy), "-c", "import mcp"], 60).returncode == 0:
        return Check("PASS", "The mcp package is installed")
    return Check("FAIL", "The mcp package is not installed", "Run: python lab.py setup --lens <your lens>")


def check_server(root: Path) -> Check:
    vpy = venv_python(root)
    if not vpy.exists():
        return Check("FAIL", "The northleaf server cannot start yet", "Run: python lab.py setup --lens <your lens>")
    try:
        result = run_quiet([str(vpy), str(root / "lab.py"), "_list-tools"], 90)
        names = json.loads(result.stdout)
    except (subprocess.SubprocessError, json.JSONDecodeError):
        names = []
    if len(names) == 16:
        return Check("PASS", "The northleaf server starts and lists 16 tools")
    return Check("FAIL", f"The northleaf server did not list 16 tools (it listed {len(names)})",
                 "Run: python lab.py setup --lens <your lens>, then doctor again.")


SAMPLE = {"hook_event_name": "PostToolUse", "tool_name": "Read", "tool_input": {"file_path": "README.md"},
          "tool_response": "ok", "session_id": "doctor"}


def check_hooks(root: Path) -> list[Check]:
    try:
        data = json.loads((root / ".claude" / "settings.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return [Check("FAIL", "No hooks are set up yet", "Run: python lab.py setup --lens <your lens>")]
    handlers = [h for groups in data.get("hooks", {}).values() for g in groups for h in g.get("hooks", [])]
    if not handlers:
        return [Check("FAIL", "No hooks are registered", "Run: python lab.py setup --lens <your lens>")]
    results = []
    for handler in handlers:
        name = Path(handler["args"][0]).name
        try:
            run = subprocess.run([handler["command"], *handler["args"]], input=json.dumps(SAMPLE), capture_output=True,
                                 text=True, timeout=30, cwd=root, env={**os.environ, "NORTHLEAF_DOCTOR": "1"})
            code, error = run.returncode, last_line(run.stderr)
        except (OSError, subprocess.SubprocessError) as exc:
            code, error = -1, str(exc)
        if code in (0, 2):  # 2 means "blocked the sample call", which is a working guard
            results.append(Check("PASS", f"{name} runs correctly"))
        else:
            results.append(Check("FAIL", f"{name} did not run correctly (exit code {code})",
                                 f"Open .claude/hooks/{name} and fix the error: {error}"))
    return results


def check_policy(root: Path) -> Check:
    sys.path.insert(0, str(root / "server"))
    try:
        from policy import PolicyError, load_policy
        return Check("PASS", f"The approval policy file is readable (mode: {load_policy(root / 'policy' / 'approval.rules.json').mode})")
    except Exception as exc:  # PolicyError carries a plain sentence
        return Check("FAIL", str(exc), "Restore policy/approval.rules.json from the zip.")


def run_doctor(root: Path, env=None, home: Path | None = None) -> list[Check]:
    results = [check_python(root), check_files(root), check_mcp_import(root), check_server(root)]
    results += check_hooks(root)
    results.append(check_policy(root))
    results.append(Check("NOTE", "Open Claude Desktop and sign in with your Enterprise Claude account. "
                                 "Then follow steps 4 and 5 in README.md to start a local thread in this folder."))
    results.append(Check("NOTE", "The first time you open this folder in Claude Code, choose Yes to trust it, "
                                 "and approve the northleaf server when it asks."))
    return results


# --- commands ---------------------------------------------------------------

def cmd_setup(args: argparse.Namespace) -> int:
    lens = args.lens
    if not lens and sys.stdin.isatty():
        say("Which lens did you choose?")
        for number, name in enumerate(LENSES, 1):
            say(f"  {number}. {name}")
        answer = input("Type a number: ").strip()
        lens = LENSES[int(answer) - 1] if answer.isdigit() and 1 <= int(answer) <= len(LENSES) else answer
    if not lens:
        say(f"Add your lens, for example: python lab.py setup --lens operations   (choices: {', '.join(LENSES)})")
        return 2
    try:
        save_lens(ROOT, lens)
        say("Looking for Python 3.10 or newer...")
        base = find_python(python_candidates())
        say("Building the lab's own Python environment (about a minute)...")
        vpy = ensure_venv(ROOT, base)
        install_requirements(ROOT, vpy)
        write_mcp_json(ROOT, vpy)
        write_settings(ROOT, vpy)
    except SetupError as exc:
        say(str(exc))
        return 1
    say(f"Setup is done. Your lens is: {lens}.")
    say("Next: run  python lab.py doctor  and fix any line that says FAIL.")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    say("Checking this computer...")
    results = run_doctor(ROOT)
    for check in results:
        say(check.line())
    failed = [c for c in results if c.status == "FAIL"]
    say()
    if failed:
        say(f"{len(failed)} problem(s) to fix. Fix the lines marked FAIL, then run: python lab.py doctor")
        return 1
    say("Everything checks out. You are ready for the event.")
    return 0


def cmd_stage(args: argparse.Namespace) -> int:
    matches = sorted((ROOT / "stages").glob(f"{int(args.n):02d}-*.md")) if (ROOT / "stages").is_dir() else []
    if not matches:
        say(f"There is no brief for stage {args.n}. The stages are 0 to 4.")
        return 2
    say(matches[0].read_text(encoding="utf-8"))
    return 0


def cmd_load_history(args: argparse.Namespace) -> int:
    sys.path.insert(0, str(ROOT / "server"))
    from loader import LoadError, load_history
    try:
        report = load_history(ROOT, ROOT / ".lab" / "record.db")
    except LoadError as exc:
        say(str(exc))
        return 1
    say(report.text())
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    if not 0 <= args.n <= 4:
        say("The stages are 0 to 4. For example: python lab.py check 1")
        return 2
    sys.path.insert(0, str(ROOT))
    import checks
    results = checks.run_checks(ROOT, args.n)
    for result in results:
        say(checks.format_result(result))
    failed = len(checks.failed(results))
    skipped = sum(1 for r in results if r.skipped)
    say("")
    if failed:
        say(f"{failed} of {len(results)} checks need work. Fix the first one and run this again.")
    else:
        say("All checks pass." + (f" ({skipped} skipped: not judged on this laptop.)" if skipped else ""))
    return 1 if failed else 0


def cmd_handin_check(args: argparse.Namespace) -> int:
    sys.path.insert(0, str(ROOT))
    import checks
    results = checks.handin_check(ROOT)
    for result in results:
        say(checks.format_result(result))
    return 1 if checks.failed(results) else 0


def cmd_merge(args: argparse.Namespace) -> int:
    sys.path.insert(0, str(ROOT))
    import checks
    ok, message = checks.merge_handins(ROOT)
    say(message)
    return 0 if ok else 1


def _has_terminal() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def cmd_score(args: argparse.Namespace) -> int:
    sys.path.insert(0, str(ROOT))
    import scorecard
    score = scorecard.compute_score(ROOT)
    baseline = scorecard.load_baseline(ROOT)
    say(scorecard.format_score(score, baseline))
    if baseline is None:
        scorecard.save_baseline(ROOT, score)
    return 0


def cmd_eval(args: argparse.Namespace) -> int:
    sys.path.insert(0, str(ROOT))
    import checks
    import scorecard
    if args.which not in (*LENSES, "all"):
        say(f"Choose a lens or all: {', '.join(LENSES)}, all. For example: python lab.py eval all")
        return 2
    results = scorecard.eval_checks(ROOT, args.which)
    for result in results:
        say(checks.format_result(result))
    failed = len(checks.failed(results))
    say("")
    say("Nothing broke and the lens tests pass." if not failed else f"{failed} of {len(results)} tests need work.")
    return 1 if failed else 0


def cmd_reset(args: argparse.Namespace) -> int:
    sys.path.insert(0, str(ROOT))
    import reset
    return reset.reset_flow(ROOT, args.to, ask=input, say=say, has_terminal=_has_terminal())


def cmd_approve(args: argparse.Namespace) -> int:
    sys.path.insert(0, str(ROOT))
    import getpass

    import approval_cli
    return approval_cli.approve_flow(ROOT, args.invoice_id, ask=input, say=say, has_terminal=_has_terminal(),
                                     user=getpass.getuser())


def cmd_watch(args: argparse.Namespace) -> int:
    sys.path.insert(0, str(ROOT))
    import getpass

    import watch
    return watch.watch_flow(ROOT, args.port, say=say, has_terminal=_has_terminal(), user=getpass.getuser())


def cmd_list_tools(args: argparse.Namespace) -> int:
    """Internal: start the server like Claude Code does and print the tool names."""
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    env = {"NORTHLEAF_PRINCIPAL": "agent:claude-code", "NORTHLEAF_DB": str(ROOT / ".lab" / "record.db"),
           "NORTHLEAF_POLICY": str(ROOT / "policy" / "approval.rules.json")}
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "server" / "northleaf_server.py")], env=env)

    async def go() -> list[str]:
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                return sorted(tool.name for tool in (await session.list_tools()).tools)

    say(json.dumps(asyncio.run(go())))
    return 0


COMMANDS = {"setup": cmd_setup, "doctor": cmd_doctor, "stage": cmd_stage, "load-history": cmd_load_history,
            "check": cmd_check, "handin-check": cmd_handin_check, "merge": cmd_merge,
            "score": cmd_score, "eval": cmd_eval, "reset": cmd_reset, "approve": cmd_approve, "watch": cmd_watch,
            "_list-tools": cmd_list_tools}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python lab.py", description="The Northleaf lab command.")
    sub = parser.add_subparsers(dest="command", metavar="command")
    setup = sub.add_parser("setup", help="Set up this computer for the lab (once, before the event)")
    setup.add_argument("--lens", help=f"Your lens:{', '.join(LENSES)}")
    sub.add_parser("doctor", help="Check that everything works")
    stage = sub.add_parser("stage", help="Show the brief for a stage")
    stage.add_argument("n", type=int, help="Stage number, 0 to 4")
    sub.add_parser("load-history", help="Stage 1: merge the four silos into one shared record")
    check = sub.add_parser("check", help="Run the checks for a stage and the stages before it")
    check.add_argument("n", type=int, help="Stage number, 0 to 4")
    sub.add_parser("handin-check", help="Check the hand-in files: sections and pointers")
    sub.add_parser("merge", help="Tech Lead: join the four lens hand-ins into one company hand-in")
    sub.add_parser("score", help="Show the four scorecard counts")
    ev = sub.add_parser("eval", help="Run the lens tests (and the earlier checks again)")
    ev.add_argument("which", help=f"A lens ({', '.join(LENSES)}) or all")
    rs = sub.add_parser("reset", help="Remove the work of a stage and later from the shared record")
    rs.add_argument("--to", type=int, required=True, help="The stage to start again from, 0 to 4")
    ap = sub.add_parser("approve", help="A person approves one invoice (needs a real terminal)")
    ap.add_argument("invoice_id", help="For example INV-0091")
    wt = sub.add_parser("watch", help="Open the local watch page (needs a real terminal; prints the approval code)")
    wt.add_argument("--port", type=int, default=8765, help="The port for the page (default 8765)")
    sub.add_parser("_list-tools", help=argparse.SUPPRESS)
    return parser


def main(argv: list[str] | None = None) -> int:
    use_utf8_output()
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] not in COMMANDS and argv[0] not in ("-h", "--help"):
        say(f"I do not know the command '{argv[0]}'. Run: python lab.py --help")
        return 2
    args = build_parser().parse_args(argv)
    if not args.command:
        build_parser().print_help()
        return 0
    return COMMANDS[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
