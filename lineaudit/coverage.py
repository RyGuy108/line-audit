"""A contract's insurance requirements against a quoted policy: every gap.

For a robotics or AI company, the gaps that hurt are the ones nobody reads:
a limit below what a customer's contract demands, a missing additional
insured term, or an AI exclusion sitting as a form number on the endorsement
list. This check reads all of them and ranks quotes by what still blocks
signing the customer contract.

requirements.json::

    {"contract": "Acme pilot MSA",
     "lines": {"general_liability": {"each_occurrence": 1000000, "aggregate": 2000000},
               "umbrella": {"each_occurrence": 5000000}},
     "terms": {"general_liability": ["additional_insured", "waiver_of_subrogation"]},
     "max_deductible": {"general_liability": 25000},
     "umbrella_fills": true}

quote.json::

    {"carrier": "Example Mutual", "premium": 48000,
     "lines": {"general_liability": {"each_occurrence": 1000000, "aggregate": 2000000,
                                     "deductible": 10000,
                                     "terms": ["additional_insured"],
                                     "endorsements": [{"form": "CG 40 47",
                                                       "title": "Exclusion - Generative AI"}]}}}
"""

from __future__ import annotations

import re
from typing import Dict, List, Sequence, Tuple

from .core import Finding, Report, num

# Verisk/ISO optional generative AI exclusions for commercial general
# liability, available from January 2026.
ISO_AI_FORMS = {"CG4047": "CG 40 47", "CG4048": "CG 40 48", "CG3508": "CG 35 08"}
AI_WORDS = re.compile(r"artificial intelligence|generative|\bai\b|machine learning|"
                      r"algorithm|autonomous", re.I)
AI_CITE = ("ISO optional generative AI exclusion endorsements (CG 40 47, CG 40 48, "
           "CG 35 08), available from January 2026; read the form attached to this quote")

UMBRELLA_FILLABLE = {"general_liability", "auto", "employers_liability", "workers_comp"}
TERM_NAMES = {"additional_insured": "additional insured",
              "waiver_of_subrogation": "waiver of subrogation",
              "primary_noncontributory": "primary and non-contributory"}


def _form_id(text: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(text).upper())


def ai_exclusions(endorsements: Sequence[dict]) -> List[Tuple[str, str]]:
    """Endorsements that look like AI exclusions, as (form, title)."""
    hits = []
    for e in endorsements or []:
        form, title = str(e.get("form", "")), str(e.get("title", ""))
        fid = _form_id(form)[:6]
        known = ISO_AI_FORMS.get(fid)
        if known or (AI_WORDS.search(title) and re.search(r"exclu", title, re.I)):
            hits.append((known or form, title))
    return hits


def check(requirements: dict, quote: dict) -> Report:
    findings: List[Finding] = []
    req_lines: Dict[str, dict] = requirements.get("lines", {})
    q_lines: Dict[str, dict] = quote.get("lines", {})
    umbrella = q_lines.get("umbrella", {})
    umbrella_room = num(umbrella.get("each_occurrence")) if requirements.get(
        "umbrella_fills", True) else 0.0
    umbrella_ai = bool(ai_exclusions(umbrella.get("endorsements", [])))
    # Umbrella capacity above what the umbrella line itself must carry.
    umbrella_room -= num(req_lines.get("umbrella", {}).get("each_occurrence"))
    umbrella_room = max(0.0, umbrella_room)

    for line, limits in req_lines.items():
        got = q_lines.get(line)
        if got is None:
            findings.append(Finding("V-MISSING", "block", line,
                                    "Required by the contract and not in this quote.",
                                    citation=requirements.get("contract", "")))
            continue
        for limit_name, need in limits.items():
            have = num(got.get(limit_name))
            if have + 1e-6 >= num(need):
                continue
            short = num(need) - have
            label = limit_name.replace("_", " ")
            if line in UMBRELLA_FILLABLE and umbrella_room >= short:
                note = (" The umbrella carries an AI exclusion, so it may not fill this "
                        "for AI-related claims.") if umbrella_ai else ""
                findings.append(Finding(
                    "V-LIMIT", "medium" if umbrella_ai else "info", f"{line} {label}",
                    f"${have:,.0f} here, ${num(need):,.0f} required. Met only with the "
                    f"umbrella; check the contract lets an umbrella count.{note}",
                    amount=short, citation=requirements.get("contract", "")))
            else:
                findings.append(Finding(
                    "V-LIMIT", "block", f"{line} {label}",
                    f"${have:,.0f} here, ${num(need):,.0f} required.", amount=short,
                    citation=requirements.get("contract", "")))

    for line, terms in requirements.get("terms", {}).items():
        have_terms = set(q_lines.get(line, {}).get("terms", []))
        for t in terms:
            if line in q_lines and t not in have_terms:
                findings.append(Finding("V-TERM", "high", line,
                                        f"No {TERM_NAMES.get(t, t.replace('_', ' '))} term.",
                                        citation=requirements.get("contract", "")))

    for line, cap in requirements.get("max_deductible", {}).items():
        d = num(q_lines.get(line, {}).get("deductible"))
        if line in q_lines and d > num(cap):
            findings.append(Finding("V-DEDUCT", "medium", line,
                                    f"Deductible ${d:,.0f} above the ${num(cap):,.0f} cap.",
                                    amount=d - num(cap)))

    for line, got in q_lines.items():
        for form, title in ai_exclusions(got.get("endorsements", [])):
            findings.append(Finding("V-AIEXCL", "block", line,
                                    f"AI exclusion attached: {form} {title}".strip() + ".",
                                    citation=AI_CITE))

    report = Report(f"Coverage check: {quote.get('carrier', 'quote')}", findings)
    blocks = sum(f.severity == "block" for f in findings)
    high = sum(f.severity == "high" for f in findings)
    report.summary = {"Contract": requirements.get("contract", ""),
                      "Carrier": quote.get("carrier", ""),
                      "Premium": f"${num(quote.get('premium')):,.0f}",
                      "Blocking gaps": blocks,
                      "Other gaps to fix": high,
                      "Meets the contract": "yes" if blocks == 0 and high == 0 else "no"}
    report.values = {"blocks": blocks, "premium": num(quote.get("premium")), "high": high}
    return report


def rank(requirements: dict, quotes: Sequence[dict]) -> List[Tuple[int, Report]]:
    """Quotes ordered by blocking gaps, then other gaps, then premium."""
    reports = [check(requirements, q) for q in quotes]
    order = sorted(range(len(quotes)), key=lambda i: (reports[i].values["blocks"],
                                                     reports[i].values["high"],
                                                     reports[i].values["premium"]))
    return [(i, reports[i]) for i in order]
