import datetime as dt
import unittest

from lineaudit import collision

RATES_S = {"body": 68, "refinish": 68, "mechanical": 125}
RATES_I = {"body": 62, "refinish": 62, "mechanical": 125}


def row(op, desc, lt, h, pt="", pp="", other=""):
    return {"operation": op, "description": desc, "labor_type": lt, "hours": h,
            "part_type": pt, "part_price": pp, "other": other}


class CollisionTests(unittest.TestCase):
    def rules(self, report):
        return sorted(f.rule for f in report.findings)

    def test_not_included_line_left_off(self):
        r = collision.audit([row("Blend", "LT fender", "refinish", 1.2)], [],
                            RATES_S, RATES_I, system="CCC")
        f = r.findings[0]
        self.assertEqual(f.rule, "C-NOTINC")
        self.assertAlmostEqual(f.amount, 81.6)
        self.assertIn("CCC", f.citation)

    def test_plain_omission(self):
        r = collision.audit([row("Repl", "Grille", "body", 0.5, "OEM", 200)], [],
                            RATES_S, RATES_I)
        self.assertEqual(r.findings[0].rule, "C-OMIT")
        self.assertAlmostEqual(r.findings[0].amount, 234.0)

    def test_hours_and_rate_add_up_to_line_gap(self):
        s = [row("Rpr", "RT fender", "body", 2.5)]
        i = [row("Rpr", "RT fender", "body", 1.5)]
        r = collision.audit(s, i, RATES_S, RATES_I)
        self.assertEqual(self.rules(r), ["C-HOURS", "C-RATE"])
        self.assertAlmostEqual(r.total("C-"), 2.5 * 68 - 1.5 * 62)

    def test_oem_downgrade(self):
        s = [row("Repl", "Bumper", "body", 1, "OEM", 600)]
        i = [row("Repl", "Bumper", "body", 1, "AM", 400)]
        r = collision.audit(s, i, RATES_S, RATES_S)
        self.assertEqual(self.rules(r), ["C-PART"])
        self.assertAlmostEqual(r.findings[0].amount, 200)

    def test_same_type_price_cut(self):
        s = [row("Repl", "Lamp", "mechanical", 0, "OEM", 500)]
        i = [row("Repl", "Lamp", "mechanical", 0, "OEM", 450)]
        r = collision.audit(s, i, RATES_S, RATES_S)
        self.assertEqual(self.rules(r), ["C-PRICE"])

    def test_other_charges_cut(self):
        s = [row("Repl", "Panel", "body", 1, other=40)]
        i = [row("Repl", "Panel", "body", 1, other=10)]
        r = collision.audit(s, i, RATES_S, RATES_S)
        self.assertEqual(r.findings[0].amount, 30)

    def test_insurer_only_line_is_info_and_left_out_of_draft(self):
        r = collision.audit([], [row("R&I", "Plate", "body", 0.2)], RATES_S, RATES_I)
        self.assertEqual(r.findings[0].severity, "info")
        self.assertNotIn("Plate", collision.supplement_draft(r))

    def test_matching_is_case_and_space_insensitive(self):
        s = [row("REFN", "rt  fender", "refinish", 1.8)]
        i = [row("Refn", "RT Fender", "refinish", 1.8)]
        r = collision.audit(s, i, RATES_S, RATES_S)
        self.assertEqual(r.findings, [])

    def test_summary_totals(self):
        s = [row("Rpr", "Door", "body", 2)]
        i = [row("Rpr", "Door", "body", 2)]
        r = collision.audit(s, i, RATES_S, RATES_I)
        self.assertEqual(r.values["shop_total"], 136)
        self.assertEqual(r.values["insurer_total"], 124)

    def test_rulebook_citation_override(self):
        rules = dict(collision.BUILTIN_RULES)
        rules["C-NOTINC"] = {"severity": "high", "citation": "CCC P-page 12, blend"}
        r = collision.audit([row("Blend", "Door", "refinish", 1)], [], RATES_S, RATES_I,
                            rules=rules)
        self.assertEqual(r.findings[0].citation, "CCC P-page 12, blend")

    def test_draft_is_marked_as_draft_and_totals(self):
        r = collision.audit([row("Blend", "Door", "refinish", 1)], [], RATES_S, RATES_I)
        d = collision.supplement_draft(r, "Main St Collision", "C-1")
        self.assertIn("claim C-1", d)
        self.assertIn("Total requested: $68.00", d)
        self.assertIn("[Draft.", d)

    def test_follow_ups_skip_weekends(self):
        friday = dt.date(2026, 12, 11)
        self.assertEqual(collision.follow_ups(friday, (1, 3)),
                         [dt.date(2026, 12, 14), dt.date(2026, 12, 16)])

    def test_reconcile(self):
        self.assertEqual(collision.reconcile(700, 500),
                         {"requested": 700, "paid": 500, "still_open": 200,
                          "recovered_pct": 71.4})
        self.assertEqual(collision.reconcile(0, 0)["recovered_pct"], 0.0)


if __name__ == "__main__":
    unittest.main()
