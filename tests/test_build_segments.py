"""Tests for skills/connections/scripts/build_segments.py (fictional fixture data only)."""
import importlib.util
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills" / "connections" / "scripts" / "build_segments.py"
FIXTURE = ROOT / "tests" / "fixtures" / "Connections.csv"

spec = importlib.util.spec_from_file_location("build_segments", SCRIPT)
bs = importlib.util.module_from_spec(spec)
sys.modules["build_segments"] = bs
spec.loader.exec_module(bs)


class ClassifierTests(unittest.TestCase):
    def test_function(self):
        cases = {
            "Head of Architecture": "Architecture",
            "Senior Data Scientist": "Data/AI",
            "Head of AI": "Data/AI",
            "Machine Learning Engineer": "Data/AI",
            "Software Engineer": "Engineering",
            "Model Risk Manager": "Risk/Compliance",
            "Talent Partner": "Talent/Recruiting",
            "Senior Recruitment Consultant": "Talent/Recruiting",
            "Chief Technology Officer": "Executive",
            "Managing Consultant": "Sales/Consulting",
            "Product Owner": "Product",
            "Gardener": "Other",
        }
        for title, expected in cases.items():
            with self.subTest(title=title):
                self.assertEqual(bs.classify_function(title), expected)

    def test_seniority(self):
        cases = {
            "Chief Technology Officer": "C-level",
            "CTO": "C-level",
            "Co-Founder & CEO": "Founder",
            "Head of Architecture": "Head/Director",
            "Partner": "Head/Director",
            "Talent Partner": "IC",
            "Product Owner": "IC",
            "Engineering Manager": "Manager",
            "Principal Architect": "Lead",
            "Enterprise Architect": "IC",
        }
        for title, expected in cases.items():
            with self.subTest(title=title):
                self.assertEqual(bs.classify_seniority(title), expected)

    def test_sector(self):
        cases = {
            "Example Bank plc": "Bank/Building Society",
            "Demo Building Society": "Bank/Building Society",
            "Lloyds Banking Group": "Bank/Building Society",
            "Lloyd's of London": "Insurer",
            "Sample Payments Ltd": "FinTech",
            "Fictional Consulting Ltd": "Consultancy/SI",
            "Mock Insurance Group": "Insurer",
            "Nowhere Bakery": "Other",
        }
        for company, expected in cases.items():
            with self.subTest(company=company):
                self.assertEqual(bs.classify_sector(company), expected)

    def test_segment_priority(self):
        self.assertEqual(bs.assign_segment("Architecture", "Head/Director", "Bank/Building Society"),
                         "Banking tech leaders")
        self.assertEqual(bs.assign_segment("Architecture", "IC", "Bank/Building Society"), "Architects & engineers")
        self.assertEqual(bs.assign_segment("Architecture", "IC", "Consultancy/SI"), "Architects & engineers")
        self.assertEqual(bs.assign_segment("Risk/Compliance", "C-level", "Bank/Building Society"),
                         "Risk, compliance & governance")
        self.assertEqual(bs.assign_segment("Other", "IC", "Other"), "Broad network")


class ReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rows = bs.load_rows(FIXTURE.read_text(encoding="utf-8-sig"))
        cls.people = bs.classify_rows(rows)
        cls.report = bs.build_report(cls.people, today=date(2026, 12, 10))

    def test_preamble_skipped_and_rows_loaded(self):
        self.assertEqual(len(self.people), 12)

    def test_segment_counts(self):
        counts = {}
        for p in self.people:
            counts[p.segment] = counts.get(p.segment, 0) + 1
        self.assertEqual(counts, {
            "Banking tech leaders": 2,
            "Architects & engineers": 2,
            "Data & AI practitioners": 2,
            "Risk, compliance & governance": 1,
            "Talent partners": 2,
            "Consulting peers": 1,
            "Broad network": 2,
        })

    def test_no_personal_data_in_report(self):
        fixture = FIXTURE.read_text(encoding="utf-8")
        for line in fixture.splitlines()[4:]:
            first, last, url = line.split(",")[:3]
            for value in (first, last, url, "linkedin.com/in"):
                with self.subTest(value=value):
                    self.assertNotIn(value, self.report)

    def test_k_anonymity_thresholds(self):
        # "Enterprise Architect" is shared by 2 people → listed; singletons are not.
        self.assertIn("Enterprise Architect (2)", self.report)
        self.assertNotIn("Model Risk Manager", self.report)
        # Only companies with ≥ 3 connections appear.
        self.assertIn("| Example Bank plc | 3 |", self.report)
        self.assertNotIn("Sample Payments Ltd |", self.report)

    def test_years(self):
        self.assertIn("| 2024 | 2 |", self.report)
        self.assertIn("| 2025 | 10 |", self.report)


class CliTests(unittest.TestCase):
    def test_cli_writes_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "segments.md"
            result = subprocess.run(
                [sys.executable, str(SCRIPT), "--input", str(FIXTURE), "--output", str(out)],
                capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(out.exists())
            self.assertNotIn("fixture-alpha", result.stdout + out.read_text())

    def test_cli_missing_input(self):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--input", "/nonexistent/Connections.csv", "--output", "/dev/null"],
            capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 2)

    def test_rejects_non_export(self):
        with self.assertRaises(ValueError):
            bs.load_rows("a,b,c\n1,2,3\n")


if __name__ == "__main__":
    unittest.main()
