"""A body shop's estimate against the insurer's: every short pay, with its reason.

Inputs are two estimate exports (CSV or JSON rows) and the labor rates each
side used. Each row is one estimate line:

    operation, description, labor_type, hours, part_type, part_price, other

``operation`` is what is done (Repl, Rpr, Refn, Blend, R&I, Scan, ...).
``labor_type`` is body, refinish, mechanical, frame or structural.
``part_type`` is OEM, AM (aftermarket), LKQ (used) or empty.

The audit never decides who is right. It lists each difference, the dollars
behind it and the kind of source a shop would cite, so an estimator can
check it and send it under the shop's own name.
"""

from __future__ import annotations

import datetime as dt
from typing import Dict, List, Optional, Sequence

from .core import Finding, Report, normalize_key, num, pair

GUIDE = ("the estimating guide's not-included operations list (P-pages) for "
         "{system}; confirm against the current edition")

# Operations the major estimating guides commonly list as not included in
# published panel times. Shops should confirm each against the guide the
# claim was written in; a rulebook file can replace any citation.
NOT_INCLUDED = {
    "blend": "Blend of adjacent panels for color match",
    "feather prime block": "Feather, prime and block on repaired areas",
    "color tint": "Color tint or let-down panel",
    "flex additive": "Flex additive for plastic parts",
    "adhesion promoter": "Adhesion promoter on raw plastic",
    "mask jambs": "Masking of jambs and openings",
    "denib": "Denib, finish sand and polish",
    "corrosion protection": "Corrosion protection and cavity wax",
    "cavity wax": "Corrosion protection and cavity wax",
    "seam sealer": "Seam sealer replacement",
    "weld thru primer": "Weld-through primer",
    "pre repair scan": "Pre-repair diagnostic scan",
    "post repair scan": "Post-repair diagnostic scan",
    "calibration": "ADAS sensor calibration",
    "clear coat": "Clear coat on blended panels",
}

OEM_TYPES = {"oem", "new oem", "oe"}

BUILTIN_RULES = {
    "C-NOTINC": {"severity": "high", "citation": GUIDE},
    "C-OMIT": {"severity": "high",
               "citation": "shop estimate line with its OEM procedure or photo support"},
    "C-HOURS": {"severity": "medium",
                "citation": "the guide's published labor time and the OEM repair procedure"},
    "C-RATE": {"severity": "medium",
               "citation": "the shop's posted labor rate for this labor type"},
    "C-PART": {"severity": "high",
               "citation": "the OEM position statement on parts for this make; check the "
                           "policy and state rules on non-OEM parts"},
    "C-PRICE": {"severity": "medium",
                "citation": "the current OEM list price for this part number"},
    "C-ADDED": {"severity": "info", "citation": ""},
}


def _key(row: dict) -> str:
    return f"{normalize_key(row.get('operation'))}|{normalize_key(row.get('description'))}"


def _label(row: dict) -> str:
    return f"{row.get('operation', '').strip()} {row.get('description', '').strip()}".strip()


def not_included_match(row: dict) -> Optional[str]:
    text = normalize_key(f"{row.get('operation', '')} {row.get('description', '')}")
    text = text.replace("&", " ").replace("/", " ")
    for needle, name in NOT_INCLUDED.items():
        if needle in text:
            return name
    return None


def line_amount(row: dict, rates: Dict[str, float]) -> float:
    rate = rates.get(normalize_key(row.get("labor_type")), 0.0)
    return round(num(row.get("hours")) * rate + num(row.get("part_price"))
                 + num(row.get("other")), 2)


def audit(shop: Sequence[dict], insurer: Sequence[dict],
          shop_rates: Dict[str, float], insurer_rates: Dict[str, float],
          rules: Optional[Dict[str, dict]] = None,
          system: str = "the information provider", claim: str = "") -> Report:
    rules = rules or BUILTIN_RULES
    shop_rates = {normalize_key(k): float(v) for k, v in shop_rates.items()}
    insurer_rates = {normalize_key(k): float(v) for k, v in insurer_rates.items()}
    findings: List[Finding] = []

    def add(rule: str, key: str, message: str, amount: float = 0.0, **detail) -> None:
        spec = rules.get(rule, BUILTIN_RULES[rule])
        findings.append(Finding(rule, spec.get("severity", BUILTIN_RULES[rule]["severity"]),
                                key, message, round(amount, 2),
                                spec.get("citation", "").format(system=system), detail))

    p = pair(shop, insurer, _key)
    for row in p.left_only:
        amount = line_amount(row, shop_rates)
        op = not_included_match(row)
        if op:
            add("C-NOTINC", _label(row),
                f"Not paid. {op} is a separate operation, not part of panel time.", amount)
        else:
            add("C-OMIT", _label(row), "Line left off the insurer's estimate.", amount)

    for s, i in p.matched:
        label = _label(s)
        lt = normalize_key(s.get("labor_type"))
        s_rate = shop_rates.get(lt, 0.0)
        i_rate = insurer_rates.get(normalize_key(i.get("labor_type")), 0.0)
        s_h, i_h = num(s.get("hours")), num(i.get("hours"))
        if i_h < s_h - 1e-9:
            add("C-HOURS", label, f"Hours cut from {s_h:g} to {i_h:g}.",
                (s_h - i_h) * s_rate, shop_hours=s_h, insurer_hours=i_h)
        if i_rate < s_rate - 1e-9 and min(s_h, i_h) > 0:
            add("C-RATE", label, f"{lt or 'labor'} rate ${i_rate:g} vs posted ${s_rate:g}.",
                min(s_h, i_h) * (s_rate - i_rate))
        s_pt, i_pt = normalize_key(s.get("part_type")), normalize_key(i.get("part_type"))
        s_pp, i_pp = num(s.get("part_price")), num(i.get("part_price"))
        if s_pt in OEM_TYPES and i_pt and i_pt not in OEM_TYPES:
            add("C-PART", label, f"OEM part written as {i.get('part_type')}.",
                max(0.0, s_pp - i_pp), shop_part=s_pp, insurer_part=i_pp)
        elif s_pp > i_pp + 0.005 and s_pt == i_pt:
            add("C-PRICE", label, f"Part price ${i_pp:,.2f} vs ${s_pp:,.2f}.", s_pp - i_pp)
        s_o, i_o = num(s.get("other")), num(i.get("other"))
        if s_o > i_o + 0.005:
            add("C-OMIT", label, f"Other charges ${i_o:,.2f} vs ${s_o:,.2f}.", s_o - i_o)

    for row in p.right_only:
        add("C-ADDED", _label(row), "On the insurer's estimate only. Check it is not a "
            "renamed version of a shop line.")

    shop_total = round(sum(line_amount(r, shop_rates) for r in shop), 2)
    ins_total = round(sum(line_amount(r, insurer_rates) for r in insurer), 2)
    report = Report(f"Supplement audit{f' for {claim}' if claim else ''}", findings)
    disputed = report.total("C-")
    report.summary = {
        "Shop estimate": f"${shop_total:,.2f}",
        "Insurer estimate": f"${ins_total:,.2f}",
        "Gap": f"${shop_total - ins_total:,.2f}",
        "Disputable in findings": f"${disputed:,.2f}",
        "Lines disputed": sum(1 for f in findings if f.severity != "info"),
    }
    report.values = {"shop_total": shop_total, "insurer_total": ins_total,
                             "disputed": disputed}
    return report


def supplement_draft(report: Report, shop_name: str = "[Shop name]",
                     claim: str = "[claim number]") -> str:
    """A plain draft for the estimator to edit and send under the shop's name."""
    items = [f for f in report.sorted() if f.severity != "info"]
    out = [f"Re: supplement request, claim {claim}", "",
           "Hello,", "",
           f"{shop_name} requests the following lines be restored on this claim:", ""]
    for n, f in enumerate(items, 1):
        source = f" Source: {f.citation}." if f.citation else ""
        out.append(f"{n}. {f.key}: {f.message} Requested: ${f.amount:,.2f}.{source}")
    total = sum(f.amount for f in items)
    out += ["", f"Total requested: ${total:,.2f}.",
            "Please respond to each line with the specific guide language or "
            "procedure behind any line you do not restore.", "", "Thank you,",
            shop_name, "", "[Draft. Check every line and source before sending.]"]
    return "\n".join(out) + "\n"


def add_business_days(start: dt.date, days: int) -> dt.date:
    d = start
    while days > 0:
        d += dt.timedelta(days=1)
        if d.weekday() < 5:
            days -= 1
    return d


def follow_ups(sent: dt.date, schedule: Sequence[int] = (3, 7, 14)) -> List[dt.date]:
    """Business-day follow-up dates after a supplement is sent."""
    return [add_business_days(sent, d) for d in schedule]


def reconcile(requested: float, paid: float) -> Dict[str, float]:
    """Compare what was paid on the supplement against what was asked."""
    requested, paid = round(requested, 2), round(paid, 2)
    return {"requested": requested, "paid": paid,
            "still_open": round(max(0.0, requested - paid), 2),
            "recovered_pct": round(100 * paid / requested, 1) if requested else 0.0}
