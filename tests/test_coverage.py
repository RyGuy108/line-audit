import copy
import unittest

from lineaudit import coverage

REQ = {"contract": "MSA",
       "lines": {"general_liability": {"each_occurrence": 2000000},
                 "tech_eo": {"each_claim": 1000000}},
       "terms": {"general_liability": ["additional_insured", "waiver_of_subrogation"]},
       "max_deductible": {"general_liability": 25000}}

GOOD = {"carrier": "Good", "premium": 50000,
        "lines": {"general_liability": {"each_occurrence": 2000000, "deductible": 5000,
                                        "terms": ["additional_insured",
                                                  "waiver_of_subrogation"]},
                  "tech_eo": {"each_claim": 1000000}}}


def rules(report):
    return sorted(f.rule for f in report.findings)


class CoverageTests(unittest.TestCase):
    def test_clean_quote(self):
        r = coverage.check(REQ, GOOD)
        self.assertEqual(r.findings, [])
        self.assertEqual(r.summary["Meets the contract"], "yes")

    def test_missing_line_and_short_limit(self):
        q = copy.deepcopy(GOOD)
        del q["lines"]["tech_eo"]
        q["lines"]["general_liability"]["each_occurrence"] = 1000000
        r = coverage.check(REQ, q)
        self.assertEqual(rules(r), ["V-LIMIT", "V-MISSING"])
        self.assertTrue(all(f.severity == "block" for f in r.findings))

    def test_umbrella_fills_shortfall(self):
        q = copy.deepcopy(GOOD)
        q["lines"]["general_liability"]["each_occurrence"] = 1000000
        q["lines"]["umbrella"] = {"each_occurrence": 5000000}
        f = coverage.check(REQ, q).findings[0]
        self.assertEqual((f.rule, f.severity), ("V-LIMIT", "info"))

    def test_umbrella_fill_off(self):
        req = dict(REQ, umbrella_fills=False)
        q = copy.deepcopy(GOOD)
        q["lines"]["general_liability"]["each_occurrence"] = 1000000
        q["lines"]["umbrella"] = {"each_occurrence": 5000000}
        self.assertEqual(coverage.check(req, q).findings[0].severity, "block")

    def test_umbrella_with_ai_exclusion_is_weaker_fill(self):
        q = copy.deepcopy(GOOD)
        q["lines"]["general_liability"]["each_occurrence"] = 1000000
        q["lines"]["umbrella"] = {"each_occurrence": 5000000,
                                  "endorsements": [{"form": "CU 01 01",
                                                    "title": "Artificial Intelligence Exclusion"}]}
        r = coverage.check(REQ, q)
        limit = next(f for f in r.findings if f.rule == "V-LIMIT")
        self.assertEqual(limit.severity, "medium")
        self.assertIn("V-AIEXCL", rules(r))

    def test_iso_ai_forms_in_any_spelling(self):
        for form in ("CG 40 47", "CG4048 01 26", "cg-35-08"):
            hits = coverage.ai_exclusions([{"form": form, "title": ""}])
            self.assertEqual(len(hits), 1, form)
        self.assertEqual(coverage.ai_exclusions([{"form": "CG 20 10",
                                                  "title": "Additional Insured"}]), [])

    def test_ai_title_needs_exclusion_word(self):
        self.assertEqual(coverage.ai_exclusions(
            [{"form": "X1", "title": "Affirmative AI coverage"}]), [])
        self.assertEqual(len(coverage.ai_exclusions(
            [{"form": "X2", "title": "Autonomous Systems Exclusion"}])), 1)

    def test_terms_and_deductible(self):
        q = copy.deepcopy(GOOD)
        q["lines"]["general_liability"]["terms"] = ["additional_insured"]
        q["lines"]["general_liability"]["deductible"] = 50000
        r = coverage.check(REQ, q)
        self.assertEqual(rules(r), ["V-DEDUCT", "V-TERM"])
        self.assertEqual(r.summary["Meets the contract"], "no")

    def test_rank_puts_fewest_blocks_first_then_premium(self):
        bad = copy.deepcopy(GOOD)
        bad["carrier"], bad["premium"] = "Cheap but excluded", 1000
        bad["lines"]["general_liability"]["endorsements"] = [{"form": "CG 40 47"}]
        pricey = dict(copy.deepcopy(GOOD), carrier="Pricey", premium=90000)
        order = [r.summary["Carrier"] for _, r in coverage.rank(REQ, [bad, pricey, GOOD])]
        self.assertEqual(order, ["Good", "Pricey", "Cheap but excluded"])


if __name__ == "__main__":
    unittest.main()
