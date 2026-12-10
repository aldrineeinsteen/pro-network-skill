"""Tests for skills/profile-review/scripts/extract_profile.py (fictional data only)."""
import contextlib
import importlib.util
import io
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "extract_profile", REPO / "skills" / "profile-review" / "scripts" / "extract_profile.py")
ep = importlib.util.module_from_spec(spec)
sys.modules["extract_profile"] = ep
spec.loader.exec_module(ep)


class ExtractTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        (d / "Profile.csv").write_text(
            "First Name,Last Name,Maiden Name,Address,Birth Date,Headline,Summary,Industry,Zip Code,Geo Location,"
            "Twitter Handles,Websites,Instant Messengers\n"
            'Testa,Example,,"1 Secret Road, Town",1 Jan 1980,Payments Architect,"I fix payments, mostly.",'
            "Banking,AB1 2CD,London,@hidden,,skype:hidden\n")
        (d / "Positions.csv").write_text(
            "Company Name,Title,Description,Location,Started On,Finished On\n"
            'Fictional Bank,Lead Architect,"Built things.",London,Jan 2020,\n'
            "Sample Payments,Engineer,,Leeds,Mar 2015,Dec 2019\n")
        (d / "Skills.csv").write_text("Name\nISO 20022\nPayments\n")
        self.md = ep.extract(d)

    def tearDown(self):
        self.tmp.cleanup()

    def test_core_fields(self):
        self.assertIn("Payments Architect", self.md)
        self.assertIn("I fix payments, mostly.", self.md)
        self.assertIn("### Experience: Lead Architect — Fictional Bank", self.md)
        self.assertIn("Jan 2020 – Present", self.md)
        self.assertIn("ISO 20022, Payments", self.md)

    def test_private_columns_never_written(self):
        for secret in ("Secret Road", "1 Jan 1980", "AB1 2CD", "@hidden", "skype:hidden"):
            self.assertNotIn(secret, self.md)


class LengthTests(unittest.TestCase):
    def test_limits(self):
        proposal = ("### Headline (option 1)\n```text\n" + "x" * 221 + "\n```\n\n"
                    "### About\n```text\nshort\n```\n\n"
                    "### Experience: Lead Architect — Fictional Bank\nscope note\n```text\n" + "y" * 1999 + "\n```\n"
                    "### Notes\n```text\nnot checked\n```\n")
        results = {(h, k): (n, lim) for h, k, n, lim in ep.check_lengths(proposal)}
        self.assertEqual(results[("Headline (option 1)", "headline")], (221, 220))
        self.assertEqual(results[("About", "about")], (5, 2600))
        self.assertEqual(results[("Experience: Lead Architect — Fictional Bank", "experience")], (1999, 2000))
        self.assertEqual(results[("Experience: Lead Architect — Fictional Bank (title)", "title")], (14, 100))
        self.assertEqual(len(results), 4)

    def test_cli_exit_code_flags_overflow(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "p.md"
            p.write_text("### Headline\n```text\n" + "x" * 300 + "\n```\n")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(ep.main(["lengths", str(p)]), 1)
            p.write_text("### Headline\n```text\nfine\n```\n")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(ep.main(["lengths", str(p)]), 0)


if __name__ == "__main__":
    unittest.main()
