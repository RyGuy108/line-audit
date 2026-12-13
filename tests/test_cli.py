import contextlib
import io
import json
import os
import tempfile
import unittest

from lineaudit.cli import main

EX = os.path.join(os.path.dirname(__file__), "..", "examples")


def run(*args):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = main(list(args))
    return code, buf.getvalue()


class CliTests(unittest.TestCase):
    def test_collision_markdown_and_draft(self):
        with tempfile.TemporaryDirectory() as d:
            draft = os.path.join(d, "draft.txt")
            code, out = run("collision", "--shop", f"{EX}/shop.csv",
                            "--insurer", f"{EX}/insurer.csv", "--rates", f"{EX}/rates.json",
                            "--system", "CCC", "--sent", "2026-12-14", "--paid", "500",
                            "--draft", draft)
            self.assertEqual(code, 0)
            self.assertIn("C-NOTINC", out)
            self.assertIn("Follow up on", out)
            with open(draft) as fh:
                self.assertIn("Total requested", fh.read())

    def test_collision_json(self):
        code, out = run("collision", "--shop", f"{EX}/shop.csv", "--insurer",
                        f"{EX}/insurer.csv", "--rates", f"{EX}/rates.json", "--format", "json")
        data = json.loads(out)
        self.assertTrue(data["findings"])

    def test_coverage_rank_and_strict(self):
        code, out = run("coverage", "--requirements", f"{EX}/requirements.json",
                        "--quote", f"{EX}/quote_a.json", "--quote", f"{EX}/quote_b.json")
        self.assertEqual(code, 0)
        self.assertLess(out.index("Carrier B"), out.index("Carrier A"))
        code, _ = run("coverage", "--requirements", f"{EX}/requirements.json",
                      "--quote", f"{EX}/quote_a.json", "--strict")
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
