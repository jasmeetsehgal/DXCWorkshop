"""python lab.py watch: a local page that shows the lab's progress and lets a person approve a payment.

Standard library only. The page listens on 127.0.0.1 and nothing else.

A web page cannot tell a person from an agent that runs curl. So an approval from the page needs three things:
a short code that is printed only in the terminal where watch runs (it is never written to a file or sent in
any answer), a role at or above the invoice's role, and a reason. Three wrong codes lock approval until watch is
started again. The approval is written through the same server code as `python lab.py approve`, as human:<user>.
"""

from __future__ import annotations

import hmac
import json
import secrets
import sqlite3
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable

import approval_cli

_SERVER = Path(__file__).resolve().parent / "server"
if _SERVER.is_dir() and str(_SERVER) not in sys.path:
    sys.path.insert(0, str(_SERVER))
import policy as policy_module  # noqa: E402
import store as store_module  # noqa: E402
from service import FIELDS  # noqa: E402

PAGE = Path(__file__).resolve().parent / "watch_page.html"
DEFAULT_PORT = 8765
MAX_WRONG = 3
MAX_BODY = 10_000
STAGES = ["Waiting to be read", "Read", "Checked", "Routed", "Reviewed", "Waiting for a person", "Approved"]
SECURITY_HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                                "connect-src 'self'; base-uri 'none'; form-action 'none'"),
}


def new_code() -> str:
    return f"{secrets.randbelow(10 ** 6):06d}"


def codes_match(given: object, expected: str) -> bool:
    """Same-time comparison. Only a text code can match."""
    return isinstance(given, str) and hmac.compare_digest(given.strip().encode("utf-8"), expected.encode("utf-8"))


def _clean(text: object, limit: int = 80) -> str:
    """Printable text only, so a name from the record cannot play tricks in the terminal."""
    return "".join(ch for ch in str(text) if ch.isprintable())[:limit]


# --- what the page shows ---------------------------------------------------------------------------------------------

def _money(cents: int | None) -> str | None:
    return None if cents is None else f"${cents / 100:,.2f}"


def _incoming_files(root: Path) -> list[str]:
    folder = root / "invoices" / "incoming"
    return sorted(f"invoices/incoming/{p.name}" for p in folder.iterdir() if p.is_file()) if folder.is_dir() else []


def _trace_tail(root: Path, limit: int = 15) -> list[dict]:
    try:
        lines = (root / ".lab" / "trace.jsonl").read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    found: list[dict] = []
    for line in reversed(lines):
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(entry, dict):
            found.append({"n": entry.get("n"), "tool": _clean(entry.get("tool", "")), "agent": _clean(entry.get("agent", "main")),
                          "summary": _clean(entry.get("summary", ""), 120), "time": _clean(entry.get("time", ""))})
        if len(found) >= limit:
            break
    return found


def _stage_of(conn: sqlite3.Connection, inv: sqlite3.Row, today: int) -> int:
    key = inv["invoice_id"]

    def has(sql: str, *args) -> bool:
        return conn.execute(sql, (key, *args)).fetchone() is not None

    if has("SELECT 1 FROM approval WHERE invoice_id = ? AND decision = 'approve'"):
        return 6
    if has("SELECT 1 FROM approval_packet WHERE invoice_id = ? AND day >= ?", today):
        return 5
    if has("SELECT 1 FROM review_note WHERE invoice_id = ? AND day >= ?", today):
        return 4
    if has("SELECT 1 FROM route WHERE invoice_id = ? AND day >= ?", today):
        return 3
    if has("SELECT 1 FROM check_result WHERE invoice_id = ? AND day >= ?", today):
        return 2
    return 1


def build_state(root: Path, gate: "ApprovalGate | None" = None) -> dict:
    """Everything the page shows, read from the shared record (read only) and the trace. Never the code."""
    state: dict = {"stages": STAGES, "invoices": [], "waiting": [], "activity": [], "tools": _trace_tail(root), "notice": "",
                   "locked": gate.locked if gate else False, "tries_left": gate.tries_left if gate else MAX_WRONG,
                   "approver": f"human:{approval_cli.person_name(gate.user)}" if gate else ""}
    db = root / ".lab" / "record.db"
    if not db.is_file():
        state["notice"] = "The shared record is not loaded yet. Run: python lab.py load-history"
        return state
    conn = sqlite3.connect(f"{db.resolve().as_uri()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        today = int(conn.execute("SELECT value FROM meta WHERE key = 'today'").fetchone()[0])
        opened = {r["source_file"]: r for r in conn.execute(
            "SELECT i.invoice_id, i.source_file, i.amount_cents, v.name AS vendor FROM invoice i "
            "LEFT JOIN vendor v ON v.vendor_id = i.vendor_id WHERE i.origin = 'incoming' ORDER BY i.invoice_id")}
        files = _incoming_files(root)
        for name in files + sorted(set(opened) - set(files), key=str):
            inv = opened.get((name or "").replace("\\", "/")) or opened.get(name)
            state["invoices"].append(_invoice_row(conn, name, inv, today))
        state["waiting"] = _waiting(conn, today)
        state["activity"] = [
            {"id": r["id"], "kind": r["kind"], "invoice_id": r["invoice_id"], "detail": _clean(r["detail"], 160),
             "agent": _clean(r["agent"] or r["principal"])}
            for r in conn.execute("SELECT * FROM event WHERE day >= ? ORDER BY id DESC LIMIT 20", (today,))]
    except sqlite3.Error:
        state["notice"] = "The shared record could not be read just now. The page will try again."
    finally:
        conn.close()
    return state


def _invoice_row(conn: sqlite3.Connection, file: str, inv: sqlite3.Row | None, today: int) -> dict:
    row = {"invoice_id": None, "file": file, "vendor": None, "amount": None, "stage": 0, "stage_name": STAGES[0],
           "queue": None, "required_role": None, "approved_by": None}
    if inv is None:
        return row
    stage = _stage_of(conn, inv, today)
    queue = conn.execute("SELECT queue FROM route WHERE invoice_id = ? AND day >= ? ORDER BY id DESC LIMIT 1",
                         (inv["invoice_id"], today)).fetchone()
    approved = conn.execute("SELECT principal FROM approval WHERE invoice_id = ? AND decision = 'approve'",
                            (inv["invoice_id"],)).fetchone()
    cents = inv["amount_cents"]
    row.update(invoice_id=inv["invoice_id"], vendor=inv["vendor"], amount=_money(cents), stage=stage, stage_name=STAGES[stage],
               queue=queue[0] if queue else None, approved_by=approved[0] if approved else None,
               required_role=store_module.required_role(cents) if cents is not None else None)
    return row


def _waiting(conn: sqlite3.Connection, today: int) -> list[dict]:
    found = conn.execute(
        "SELECT p.invoice_id, p.summary, i.amount_cents, v.name AS vendor FROM approval_packet p "
        "JOIN invoice i ON i.invoice_id = p.invoice_id LEFT JOIN vendor v ON v.vendor_id = i.vendor_id "
        "WHERE p.day >= ? AND p.id = (SELECT MAX(id) FROM approval_packet WHERE invoice_id = p.invoice_id) "
        "AND p.invoice_id NOT IN (SELECT invoice_id FROM approval WHERE decision = 'approve') ORDER BY p.invoice_id", (today,))
    out = []
    for r in found:
        queue = conn.execute("SELECT queue FROM route WHERE invoice_id = ? AND day >= ? ORDER BY id DESC LIMIT 1",
                             (r["invoice_id"], today)).fetchone()
        out.append({"invoice_id": r["invoice_id"], "vendor": r["vendor"], "amount": _money(r["amount_cents"]),
                    "required_role": store_module.required_role(r["amount_cents"] or 0), "summary": _clean(r["summary"], 300),
                    "queue": queue[0] if queue else None})
    return out


# --- the approval ----------------------------------------------------------------------------------------------------

class ApprovalGate:
    """Holds the code and the count of wrong codes. Every approval from the page goes through approve()."""

    def __init__(self, root: Path, code: str, user: str, say: Callable[[str], None], max_wrong: int = MAX_WRONG) -> None:
        self.root, self.user, self.say, self.max_wrong = root, user, say, max_wrong
        self._code = code
        self._wrong = 0
        self._lock = threading.Lock()

    @property
    def locked(self) -> bool:
        return self._wrong >= self.max_wrong

    @property
    def tries_left(self) -> int:
        return max(0, self.max_wrong - self._wrong)

    def approve(self, body: object) -> tuple[int, dict]:
        with self._lock:
            return self._approve(body)

    def _approve(self, body: object) -> tuple[int, dict]:
        if self.locked:
            return 423, {"error": "Approval is locked because of wrong codes. In the terminal, stop watch (Ctrl+C) and "
                                  "run python lab.py watch again to get a new code."}
        if not isinstance(body, dict):
            return 400, {"error": "I could not read that request."}
        if not codes_match(body.get("code"), self._code):
            return self._wrong_code()
        self._wrong = 0
        invoice_id, role, reason = body.get("invoice_id"), body.get("role"), body.get("reason")
        if not isinstance(invoice_id, str) or not invoice_id.strip():
            return 400, {"error": "Choose an invoice."}
        if not isinstance(role, str) or role not in store_module.ROLE_ORDER:
            return 400, {"error": "Choose a role: Department Manager, Finance Director or CFO."}
        if not isinstance(reason, str) or not reason.strip():
            return 400, {"error": "Give a reason for the approval."}
        invoice_id = invoice_id.strip().upper()
        try:
            result = approval_cli.record_approval(self.root, invoice_id, self.user, role, reason, self._evidence(invoice_id))
        except store_module.NorthleafError as exc:
            return (403 if str(exc).startswith("Denied by policy") else 400), {"error": str(exc)}
        except policy_module.PolicyError as exc:
            return 400, {"error": str(exc)}
        except (OSError, sqlite3.Error):
            return 400, {"error": "The shared record could not be written just now. Try again."}
        self.say(f"Approved: {result['approval_id']} for {_clean(invoice_id)} as {result['principal']} ({role}).")
        return 200, {"approval_id": result["approval_id"], "invoice_id": invoice_id, "principal": result["principal"], "role": role}

    def _wrong_code(self) -> tuple[int, dict]:
        self._wrong += 1
        if self.locked:
            self.say(f"Wrong code ({self._wrong} of {self.max_wrong}). Approval from the page is now LOCKED. "
                     "Stop watch (Ctrl+C) and run it again for a new code.")
            return 403, {"error": "That code is not right. Approval is now locked. In the terminal, stop watch (Ctrl+C) "
                                  "and run python lab.py watch again."}
        self.say(f"Wrong code from the page ({self._wrong} of {self.max_wrong}).")
        return 403, {"error": f"That code is not right. {self.tries_left} tries left."}

    def _evidence(self, invoice_id: str) -> str:
        """The invoice's latest event, the same default as `approve`."""
        try:
            with store_module.Store(self.root / ".lab" / "record.db").connect() as conn:
                latest = conn.execute("SELECT MAX(id) FROM event WHERE invoice_id = ?", (invoice_id,)).fetchone()[0]
        except (OSError, sqlite3.Error):
            return ""
        return f"[evt:{latest}]" if latest else ""


# --- the web server --------------------------------------------------------------------------------------------------

class WatchServer(ThreadingHTTPServer):
    allow_reuse_address = False  # on Windows, reuse would let a second program share this port
    daemon_threads = True
    root: Path
    gate: ApprovalGate

    def handle_error(self, request, client_address) -> None:
        """A browser tab that closes mid-request is normal. Say nothing about it in the participant's terminal."""
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(request, client_address)


class Handler(BaseHTTPRequestHandler):
    server: WatchServer
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args) -> None:  # noqa: A002  (the terminal shows approvals, not every request)
        return

    # -- sending
    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for name, value in SECURITY_HEADERS.items():
            self.send_header(name, value)
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, data: dict) -> None:
        self._send(status, json.dumps(data).encode("utf-8"), "application/json; charset=utf-8")

    # -- the rules every request follows
    def _port(self) -> int:
        return self.server.server_address[1]

    def _same_place(self) -> bool:
        names = {f"127.0.0.1:{self._port()}", f"localhost:{self._port()}"}
        if self.headers.get("Host", "") not in names:
            return False
        origin = self.headers.get("Origin")
        return origin is None or origin in {f"http://{n}" for n in names}

    def _path(self) -> str:
        return self.path.split("?", 1)[0]

    def do_GET(self) -> None:  # noqa: N802
        if not self._same_place():
            return self._json(403, {"error": "This page only answers on 127.0.0.1."})
        path = self._path()
        if path == "/":
            try:
                return self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            except OSError:
                return self._json(500, {"error": "The page file watch_page.html is missing. Restore it from the zip."})
        if path == "/api/state":
            return self._json(200, build_state(self.server.root, self.server.gate))
        self._json(404, {"error": "There is nothing here."})

    def _read_body(self) -> tuple[int, bytes]:
        """Read the whole request body before answering. Answering first and closing can reset the connection on Windows."""
        try:
            length = int(self.headers.get("Content-Length", "0") or "0")
        except ValueError:
            return -1, b""
        if length < 0:
            return -1, b""
        data = self.rfile.read(min(length, 1_000_000))
        return length, data

    def _refuse_method(self) -> None:
        self.close_connection = True
        self._read_body()
        self._json(405, {"error": "This page only answers GET and POST."})

    do_PUT = do_DELETE = do_PATCH = _refuse_method  # noqa: N815

    def do_POST(self) -> None:  # noqa: N802
        self.close_connection = True  # a refusal may leave the connection in an odd state, so never reuse it
        length, raw = self._read_body()
        if not self._same_place():
            return self._json(403, {"error": "This page only answers on 127.0.0.1."})
        if self._path() != "/api/approve":
            return self._json(404, {"error": "There is nothing here."})
        if self.headers.get("Content-Type", "").split(";")[0].strip().lower() != "application/json":
            return self._json(415, {"error": "Send JSON."})
        if length < 0:
            return self._json(400, {"error": "I could not read that request."})
        if length > MAX_BODY:
            return self._json(413, {"error": "That request is too big."})
        try:
            body = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return self._json(400, {"error": "I could not read that request."})
        status, answer = self.server.gate.approve(body)
        self._json(status, answer)


def make_server(root: Path, gate: ApprovalGate, port: int = DEFAULT_PORT) -> WatchServer:
    server = WatchServer(("127.0.0.1", port), Handler)
    server.root, server.gate = root, gate
    return server


# --- the command -------------------------------------------------------------------------------------------------------

def watch_flow(root: Path, port: int, say: Callable[[str], None], has_terminal: bool, user: str,
               run: Callable[[WatchServer], None] | None = None) -> int:
    if not has_terminal:
        say("This command needs a real terminal window, because the approval code is shown only there. "
            "Open a terminal yourself and run: python lab.py watch")
        return 2
    if not (root / ".lab" / "record.db").is_file():
        say("The shared record is not loaded yet. Run: python lab.py load-history")
        return 1
    code = new_code()
    try:
        server = make_server(root, ApprovalGate(root, code, user, say), port)
    except OSError:
        say(f"Port {port} is busy. Pick another one, for example: python lab.py watch --port {port + 1}")
        return 1
    say("The watch page is running.")
    say(f"  Open this address in your browser: http://127.0.0.1:{server.server_address[1]}/")
    say(f"  Approval code (for the Approve button only): {code}")
    say("Keep this window open. Only a person should type the code. Press Ctrl+C to stop.")
    try:
        (run or (lambda s: s.serve_forever()))(server)
    except KeyboardInterrupt:
        say("Stopped.")
    finally:
        server.server_close()
    return 0
