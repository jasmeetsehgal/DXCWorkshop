"""Evidence pointers and hand-in files.

A pointer is a small tag that points at proof: [evt:332], [inv:INV-0061.amount],
[file:silos/support/vendor_emails.jsonl#L14], [appr:APR-0107] or [trace:57].
A fact is only a fact when every pointer on it resolves.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

POINTER = re.compile(r"\[(evt|inv|file|appr|trace):([^\]\s]+)\]")
COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$")
BULLET = re.compile(r"^\s{0,3}(?:[-*+]|\d+[.)])\s+(.*)$")
CONFIRM = re.compile(r"would confirm\s*[:：\-–—]\s*(.+)", re.IGNORECASE | re.DOTALL)
FILE_REF = re.compile(r"^(?P<path>[^#]+)#L(?P<line>\d+)$")
# Words are counted for English and Japanese. Japanese has no spaces, so two characters count as one word.
ASCII_WORD = re.compile(r"[A-Za-z0-9]+")
FULL_WIDTH_WORD = re.compile(r"[０-９Ａ-Ｚａ-ｚ]+")
JAPANESE_CHAR = re.compile(r"[々ぁ-ゖゝゞァ-ヺー-ヾ"
                           r"㐀-䶿一-鿿豈-﫿ｦ-ﾟ]")

POINTABLE_FOLDERS = ("silos", "invoices", "data", "policy")
# Columns of an invoice that a pointer may name, written the way people say them.
INVOICE_COLUMNS = {"amount": "amount_cents", "vendor": "vendor_id", "po": "po_id", "received_day": "received_day",
                   "closed_day": "closed_day", "vendor_invoice_no": "vendor_invoice_no"}
SECTION_NAMES = {"facts": "facts", "fact": "facts", "conjecture": "conjecture", "conjectures": "conjecture",
                 "next step": "next step", "next steps": "next step", "limits": "limits", "limit": "limits"}


@dataclass(frozen=True)
class Pointer:
    kind: str
    ref: str
    raw: str


@dataclass(frozen=True)
class Resolution:
    pointer: Pointer
    ok: bool
    why: str = ""


@dataclass(frozen=True)
class Item:
    text: str
    pointers: list[Pointer]


@dataclass
class Handin:
    sections: dict[str, list[Item]] = field(default_factory=dict)


@dataclass(frozen=True)
class FactStatus:
    item: Item
    resolved: bool
    problem: str = ""


def find_pointers(text: str) -> list[Pointer]:
    return [Pointer(m.group(1), m.group(2), m.group(0)) for m in POINTER.finditer(text)]


# --- resolving ---------------------------------------------------------------------

class Resolver:
    """Checks pointers against the lab folder and the shared record. Never changes either."""

    def __init__(self, root: Path, db_path: Path | None) -> None:
        self.root = Path(root)
        self.db_path = Path(db_path) if db_path else None

    def resolve(self, pointer: Pointer) -> Resolution:
        handler = {"evt": self._event, "inv": self._invoice, "file": self._file, "appr": self._approval,
                   "trace": self._trace}[pointer.kind]
        ok, why = handler(pointer.ref)
        return Resolution(pointer, ok, why)

    # -- the record --
    def _ask(self, sql: str, params: tuple = ()) -> tuple[bool, object]:
        """Run one read-only query. Returns (record_available, first_row_or_message)."""
        if self.db_path is None or not self.db_path.exists():
            return False, "The shared record is not loaded yet. Run: python lab.py load-history"
        try:
            conn = sqlite3.connect(f"file:{self.db_path.as_posix()}?mode=ro", uri=True)
            try:
                return True, conn.execute(sql, params).fetchone()
            finally:
                conn.close()
        except sqlite3.Error:
            return False, "The shared record cannot be read. Run: python lab.py reset --to 1"

    def _event(self, ref: str) -> tuple[bool, str]:
        if not ref.isdigit():
            return False, f"'{ref}' is not an event number."
        ok, row = self._ask("SELECT id FROM event WHERE id = ?", (int(ref),))
        if not ok:
            return False, str(row)
        return (True, "") if row else (False, f"There is no event number {ref} in the shared record.")

    def _invoice(self, ref: str) -> tuple[bool, str]:
        invoice, dot, name = ref.partition(".")
        if not dot or not name:
            return False, f"'{ref}' needs a field, for example [inv:{invoice or 'INV-0061'}.amount]."
        ok, row = self._ask("SELECT * FROM invoice WHERE invoice_id = ?", (invoice,))
        if not ok:
            return False, str(row)
        if not row:
            return False, f"There is no invoice {invoice} in the shared record."
        if name in INVOICE_COLUMNS:
            has = self._ask(f"SELECT {INVOICE_COLUMNS[name]} FROM invoice WHERE invoice_id = ?", (invoice,))[1]
            return (True, "") if has and has[0] is not None else (False, f"Invoice {invoice} has no {name} yet.")
        if name == "queue":
            has = self._ask("SELECT 1 FROM route WHERE invoice_id = ?", (invoice,))[1]
            return (True, "") if has else (False, f"Invoice {invoice} has no queue yet.")
        has = self._ask("SELECT 1 FROM field_value WHERE invoice_id = ? AND field = ?", (invoice, name))[1]
        return (True, "") if has else (False, f"Invoice {invoice} has no value written for {name}.")

    def _approval(self, ref: str) -> tuple[bool, str]:
        ok, row = self._ask("SELECT approval_id FROM approval WHERE approval_id = ?", (ref,))
        if not ok:
            return False, str(row)
        return (True, "") if row else (False, f"There is no approval {ref} in the approval log.")

    # -- files --
    def _file(self, ref: str) -> tuple[bool, str]:
        match = FILE_REF.match(ref)
        if not match:
            return False, f"'{ref}' needs a line, for example [file:silos/support/vendor_emails.jsonl#L14]."
        rel, number = match.group("path"), int(match.group("line"))
        norm = rel.replace("\\", "/")
        if norm.startswith("/") or re.match(r"^[A-Za-z]:", norm) or ".." in norm.split("/"):
            return False, f"'{rel}' is outside the lab folder. Point at a file in {self._folders()}."
        if norm.split("/")[0] not in POINTABLE_FOLDERS:
            return False, f"'{rel}' is not a file you can point at. Point at a file in {self._folders()}."
        path = self.root / norm
        if not path.is_file():
            return False, f"The file {rel} does not exist."
        try:
            total = len(path.read_text(encoding="utf-8").splitlines())
        except (OSError, UnicodeDecodeError):
            return False, f"The file {rel} cannot be read as text."
        if number < 1 or number > total:
            return False, f"Line {number} of {rel} does not exist. The file has {total} lines."
        return True, ""

    def _folders(self) -> str:
        return ", ".join(f"{name}/" for name in POINTABLE_FOLDERS)

    def _trace(self, ref: str) -> tuple[bool, str]:
        trace = self.root / ".lab" / "trace.jsonl"
        if not ref.isdigit() or int(ref) < 1:
            return False, f"'{ref}' is not a trace line number."
        if not trace.is_file():
            return False, "There is no trace yet. The trace fills as Claude Code uses tools in this folder."
        total = len(trace.read_text(encoding="utf-8").splitlines())
        if int(ref) > total:
            return False, f"Trace line {ref} does not exist. The trace has {total} lines."
        return True, ""


# --- hand-in files --------------------------------------------------------------------

def parse_handin(text: str) -> Handin:
    """Split a hand-in into Facts, Conjecture, Next step and Limits. HTML comments are ignored."""
    sections: dict[str, list[Item]] = {}
    current: str | None = None
    blocks: list[list[str]] = []  # items of the current section, each a list of lines

    def close() -> None:
        if current is not None:
            for lines in blocks:
                body = " ".join(part.strip() for part in lines).strip()
                if body:
                    sections[current].append(Item(body, find_pointers(body)))
        blocks.clear()

    for line in COMMENT.sub("", text).splitlines():
        heading = HEADING.match(line)
        if heading:
            close()
            name = SECTION_NAMES.get(re.sub(r"[^a-z ]", "", heading.group(2).lower()).strip())
            current = name
            if name:
                sections.setdefault(name, [])
            continue
        if current is None:
            continue
        bullet = BULLET.match(line)
        if bullet:
            blocks.append([bullet.group(1)])
        elif not line.strip():
            if blocks and blocks[-1]:
                blocks.append([])  # a blank line ends a plain paragraph
        elif blocks and blocks[-1]:
            blocks[-1].append(line)  # a line under a bullet or paragraph continues it
        else:
            blocks.append([line])
    close()
    return Handin(sections)


def word_count(text: str) -> int:
    """English and full-width words, plus one word for every two Japanese characters."""
    return (len(ASCII_WORD.findall(text)) + len(FULL_WIDTH_WORD.findall(text))
            + len(JAPANESE_CHAR.findall(text)) // 2)


def says_what_would_confirm(text: str) -> bool:
    """A conjecture must say what would confirm it: 'Would confirm:' plus at least two words."""
    match = CONFIRM.search(text)
    return bool(match) and word_count(match.group(1)) >= 2


def fact_report(handin: Handin, resolver: Resolver) -> list[FactStatus]:
    """One status per fact: it needs at least one pointer and every pointer must resolve."""
    report: list[FactStatus] = []
    for item in handin.sections.get("facts", []):
        if not item.pointers:
            report.append(FactStatus(item, False, f"This fact has no pointer: \"{_short(item.text)}\""))
            continue
        bad = [r for r in (resolver.resolve(p) for p in item.pointers) if not r.ok]
        report.append(FactStatus(item, not bad, bad[0].why if bad else ""))
    return report


def _short(text: str, limit: int = 60) -> str:
    text = POINTER.sub("", text).strip()
    return text if len(text) <= limit else text[: limit - 3] + "..."
