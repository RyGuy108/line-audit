"""Shared engine: pair two line-item lists, run rules, collect cited findings.

Both uses (a body shop's estimate against an insurer's, and a contract's
insurance requirements against a quoted policy) have the same shape: two
lists that should agree, a rulebook that says why a difference matters, and
a person who needs every finding with its reason and its source.
"""

from __future__ import annotations

import csv
import json
from dataclasses import asdict, dataclass, field
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

SEVERITIES = ("block", "high", "medium", "info")


@dataclass
class Finding:
    rule: str
    severity: str
    key: str
    message: str
    amount: float = 0.0
    citation: str = ""
    detail: Dict[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.severity not in SEVERITIES:
            raise ValueError(f"unknown severity {self.severity!r}")


@dataclass
class Pairing:
    matched: List[Tuple[dict, dict]]
    left_only: List[dict]
    right_only: List[dict]


def normalize_key(value: object) -> str:
    return " ".join(str(value or "").lower().replace("-", " ").split())


def pair(left: Sequence[dict], right: Sequence[dict],
         key: Callable[[dict], str]) -> Pairing:
    """Pair rows by key. Repeated keys pair in order; extras stay unpaired."""
    buckets: Dict[str, List[dict]] = {}
    for row in right:
        buckets.setdefault(key(row), []).append(row)
    matched, left_only = [], []
    for row in left:
        queue = buckets.get(key(row))
        if queue:
            matched.append((row, queue.pop(0)))
        else:
            left_only.append(row)
    right_only = [r for rows in buckets.values() for r in rows]
    return Pairing(matched, left_only, right_only)


@dataclass
class Report:
    title: str
    findings: List[Finding]
    summary: Dict[str, object] = field(default_factory=dict)
    values: Dict[str, float] = field(default_factory=dict)

    def sorted(self) -> List[Finding]:
        order = {s: i for i, s in enumerate(SEVERITIES)}
        return sorted(self.findings, key=lambda f: (order[f.severity], -f.amount, f.key))

    def total(self, rule_prefix: str = "") -> float:
        return round(sum(f.amount for f in self.findings
                         if f.rule.startswith(rule_prefix)), 2)

    def to_json(self) -> str:
        return json.dumps({"title": self.title, "summary": self.summary,
                           "findings": [asdict(f) for f in self.sorted()]},
                          indent=2, sort_keys=True)

    def to_markdown(self) -> str:
        lines = [f"# {self.title}", ""]
        for k, v in self.summary.items():
            lines.append(f"- **{k}:** {v}")
        lines += ["", "| Severity | Rule | Line | Amount | Finding | Source |",
                  "|---|---|---|---:|---|---|"]
        for f in self.sorted():
            amount = f"${f.amount:,.2f}" if f.amount else ""
            lines.append(f"| {f.severity} | {f.rule} | {f.key} | {amount} | "
                         f"{f.message} | {f.citation} |")
        if not self.findings:
            lines.append("| | | | | No findings. | |")
        return "\n".join(lines) + "\n"


def read_rows(path: str) -> List[dict]:
    """Read a CSV or JSON list of objects."""
    if path.endswith(".json"):
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, list):
            raise ValueError(f"{path}: expected a JSON list")
        return data
    with open(path, newline="", encoding="utf-8") as fh:
        return [dict(r) for r in csv.DictReader(fh)]


def num(value: object, default: float = 0.0) -> float:
    if value in (None, ""):
        return default
    try:
        return float(str(value).replace("$", "").replace(",", ""))
    except ValueError as exc:
        raise ValueError(f"not a number: {value!r}") from exc


def load_rulebook(path: Optional[str], builtin: Dict[str, dict]) -> Dict[str, dict]:
    """Built-in rules, overridden or extended by a JSON file keyed by rule id."""
    rules = {k: dict(v) for k, v in builtin.items()}
    if path:
        with open(path, encoding="utf-8") as fh:
            extra = json.load(fh)
        for rid, spec in extra.items():
            rules.setdefault(rid, {}).update(spec)
    return rules


def first(items: Iterable[Finding], rule: str) -> Optional[Finding]:
    return next((f for f in items if f.rule == rule), None)
