import unittest

from lineaudit.core import Finding, Report, load_rulebook, normalize_key, num, pair


class CoreTests(unittest.TestCase):
    def test_pair_handles_repeats_in_order(self):
        left = [{"k": "a", "n": 1}, {"k": "a", "n": 2}, {"k": "b", "n": 3}]
        right = [{"k": "a", "n": 10}, {"k": "c", "n": 30}]
        p = pair(left, right, lambda r: r["k"])
        self.assertEqual([(a["n"], b["n"]) for a, b in p.matched], [(1, 10)])
        self.assertEqual([r["n"] for r in p.left_only], [2, 3])
        self.assertEqual([r["n"] for r in p.right_only], [30])

    def test_normalize_key(self):
        self.assertEqual(normalize_key("  Feather-Prime  Block "), "feather prime block")

    def test_num(self):
        self.assertEqual(num("$1,234.50"), 1234.5)
        self.assertEqual(num(""), 0.0)
        with self.assertRaises(ValueError):
            num("abc")

    def test_bad_severity(self):
        with self.assertRaises(ValueError):
            Finding("X", "urgent", "k", "m")

    def test_report_sort_and_total(self):
        r = Report("t", [Finding("A-1", "medium", "x", "m", 5),
                         Finding("A-2", "block", "y", "m", 1),
                         Finding("B-1", "medium", "z", "m", 9)])
        self.assertEqual([f.key for f in r.sorted()], ["y", "z", "x"])
        self.assertEqual(r.total("A-"), 6)
        self.assertIn("| block | A-2 | y |", r.to_markdown())
        self.assertIn('"findings"', r.to_json())

    def test_empty_report_says_so(self):
        self.assertIn("No findings.", Report("t", []).to_markdown())

    def test_rulebook_override(self):
        import json, tempfile, os
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump({"R1": {"citation": "mine"}, "R2": {"severity": "info"}}, fh)
        try:
            rules = load_rulebook(fh.name, {"R1": {"severity": "high", "citation": "x"}})
        finally:
            os.unlink(fh.name)
        self.assertEqual(rules["R1"], {"severity": "high", "citation": "mine"})
        self.assertEqual(rules["R2"], {"severity": "info"})


if __name__ == "__main__":
    unittest.main()
