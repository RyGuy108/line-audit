from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from typing import List, Optional

from . import __version__, collision, coverage
from .core import load_rulebook, read_rows


def _load_json(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _emit(text: str, out: Optional[str]) -> None:
    if out:
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(text)
    else:
        sys.stdout.write(text)


def cmd_collision(a: argparse.Namespace) -> int:
    rates = _load_json(a.rates)
    rules = load_rulebook(a.rules, collision.BUILTIN_RULES)
    report = collision.audit(read_rows(a.shop), read_rows(a.insurer),
                             rates.get("shop", {}), rates.get("insurer", {}),
                             rules=rules, system=a.system, claim=a.claim)
    if a.sent:
        dates = collision.follow_ups(dt.date.fromisoformat(a.sent))
        report.summary["Follow up on"] = ", ".join(d.isoformat() for d in dates)
    if a.paid is not None:
        rec = collision.reconcile(report.values["disputed"], a.paid)
        report.summary["Paid on supplement"] = (
            f"${rec['paid']:,.2f} of ${rec['requested']:,.2f} "
            f"({rec['recovered_pct']}%), ${rec['still_open']:,.2f} still open")
    _emit(report.to_json() + "\n" if a.format == "json" else report.to_markdown(), a.out)
    if a.draft:
        with open(a.draft, "w", encoding="utf-8") as fh:
            fh.write(collision.supplement_draft(report, a.shop_name, a.claim or "[claim number]"))
    return 0


def cmd_coverage(a: argparse.Namespace) -> int:
    req = _load_json(a.requirements)
    quotes = [_load_json(q) for q in a.quote]
    ranked = coverage.rank(req, quotes)
    if a.format == "json":
        text = json.dumps([json.loads(r.to_json()) for _, r in ranked], indent=2) + "\n"
    else:
        parts = []
        for n, (_, r) in enumerate(ranked, 1):
            parts.append(r.to_markdown().replace("# ", f"# {n}. ", 1))
        text = "\n".join(parts)
    _emit(text, a.out)
    best = ranked[0][1]
    return 2 if a.strict and best.values["blocks"] else 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="line-audit", description=__doc__)
    p.add_argument("--version", action="version", version=f"line-audit {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("collision", help="shop estimate vs insurer estimate")
    c.add_argument("--shop", required=True)
    c.add_argument("--insurer", required=True)
    c.add_argument("--rates", required=True, help='JSON {"shop": {...}, "insurer": {...}}')
    c.add_argument("--rules", help="JSON rulebook overriding citations or severities")
    c.add_argument("--system", default="the information provider",
                   help="estimating system the claim was written in, e.g. CCC")
    c.add_argument("--claim", default="")
    c.add_argument("--shop-name", default="[Shop name]")
    c.add_argument("--sent", help="date the supplement went out, for follow-up dates")
    c.add_argument("--paid", type=float, help="amount paid on the supplement")
    c.add_argument("--draft", help="write a supplement draft to this file")
    c.add_argument("--format", choices=("md", "json"), default="md")
    c.add_argument("--out")
    c.set_defaults(func=cmd_collision)

    v = sub.add_parser("coverage", help="contract requirements vs quoted policies")
    v.add_argument("--requirements", required=True)
    v.add_argument("--quote", required=True, action="append")
    v.add_argument("--format", choices=("md", "json"), default="md")
    v.add_argument("--strict", action="store_true",
                   help="exit 2 when even the best quote has a blocking gap")
    v.add_argument("--out")
    v.set_defaults(func=cmd_coverage)
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)
