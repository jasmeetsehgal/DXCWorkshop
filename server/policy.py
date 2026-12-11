"""The policy file: a short list of rules the server reads on every call.

Rules are checked in order and the first match wins. If no rule matches, the
answer is the default, which is deny. In log-only mode a deny is written down
as "would-deny" and the call still goes through. In enforce mode it is blocked.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path

MODES = ("log-only", "enforce")


class PolicyError(Exception):
    """A problem with the policy file, written as a plain sentence."""


@dataclass(frozen=True)
class Decision:
    outcome: str  # permit, deny, or would-deny
    allowed: bool


@dataclass(frozen=True)
class Policy:
    mode: str
    default: str
    rules: tuple[dict, ...]

    def decide(self, tool: str, principal: str) -> str:
        for rule in self.rules:
            if fnmatchcase(tool, rule["tool"]) and fnmatchcase(principal, rule["principal"]):
                return rule["effect"]
        return self.default

    def evaluate(self, tool: str, principal: str) -> Decision:
        raw = self.decide(tool, principal)
        if raw == "permit":
            return Decision("permit", True)
        if self.mode == "log-only":
            return Decision("would-deny", True)
        return Decision("deny", False)


def load_policy(path: Path) -> Policy:
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        raise PolicyError(f"The policy file is missing: {path}. Run: python lab.py setup") from None
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        raise PolicyError(f"The policy file is not valid JSON: {path}. Fix the last edit you made.") from None
    mode = data.get("mode")
    if mode not in MODES:
        raise PolicyError(f'The policy mode must be "log-only" or "enforce", not "{mode}".')
    default = data.get("default", "deny")
    if default not in ("deny", "permit"):
        raise PolicyError('The policy default must be "deny" or "permit".')
    return Policy(mode, default, tuple(data.get("rules", [])))


def principal_from_env(env: dict) -> str:
    """Who is calling. Anything unclear counts as an agent, which is the safe answer."""
    value = env.get("NORTHLEAF_PRINCIPAL", "")
    kind, _, name = value.partition(":")
    if kind in ("agent", "human") and name:
        return value
    return "agent:unknown"
