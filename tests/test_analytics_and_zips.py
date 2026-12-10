"""Tests for the analytics-export parser and the claude.ai zip builder (synthetic data only)."""
import contextlib
import importlib.util
import io
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

REPO = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


pa = load("parse_analytics_export", REPO / "skills" / "analytics-retro" / "scripts" / "parse_analytics_export.py")
bz = load("build_skill_zips", REPO / "scripts" / "build_skill_zips.py")


def make_xlsx(path: Path, sheets: dict):
    """Minimal workbook using shared strings, like Excel writes."""
    strings, index = [], {}

    def cell(ref, value):
        if isinstance(value, (int, float)):
            return f'<c r="{ref}"><v>{value}</v></c>'
        if value not in index:
            index[value] = len(strings)
            strings.append(value)
        return f'<c r="{ref}" t="s"><v>{index[value]}</v></c>'

    def col(i):
        s = ""
        i += 1
        while i:
            i, r = divmod(i - 1, 26)
            s = chr(65 + r) + s
        return s

    sheet_xml = {}
    for n, (name, rows) in enumerate(sheets.items(), 1):
        body = "".join(
            f'<row r="{r}">' + "".join(cell(f"{col(c)}{r}", v) for c, v in enumerate(row) if v != "") + "</row>"
            for r, row in enumerate(rows, 1))
        sheet_xml[n] = ('<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                        f"<sheetData>{body}</sheetData></worksheet>")
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("xl/workbook.xml",
                   '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
                   + "".join(f'<sheet name="{escape(nm)}" sheetId="{i}" r:id="rId{i}"/>'
                             for i, nm in enumerate(sheets, 1)) + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   + "".join(f'<Relationship Id="rId{i}" Type="worksheet" Target="worksheets/sheet{i}.xml"/>'
                             for i in sheet_xml) + "</Relationships>")
        for i, xml in sheet_xml.items():
            z.writestr(f"xl/worksheets/sheet{i}.xml", xml)
        z.writestr("xl/sharedStrings.xml",
                   '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                   + "".join(f"<si><t>{escape(s)}</t></si>" for s in strings) + "</sst>")


class AnalyticsExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.path = Path(cls.tmp.name) / "export.xlsx"
        make_xlsx(cls.path, {
            "DISCOVERY": [["Overall Performance", "1/4/2027 - 1/15/2027"], ["Impressions", 12000],
                          ["Members reached", 5400]],
            "ENGAGEMENT": [["Date", "Impressions", "Engagements"], ["1/4/2027", 3000, 120], ["1/5/2027", 2500, 60]],
            "TOP POSTS": [["Maximum of 50 posts available to include in this list"], [],
                          ["Post URL", "Post publish date", "Engagements", "", "Post URL", "Post publish date", "Impressions"],
                          ["https://www.linkedin.com/feed/update/urn:li:share:1", 46391, 120, "",
                           "https://www.linkedin.com/feed/update/urn:li:share:1", 46391, 3000],
                          ["https://www.linkedin.com/feed/update/urn:li:share:2", "1/5/2027", 60, "",
                           "https://www.linkedin.com/feed/update/urn:li:share:2", "1/5/2027", 2500]],
        })
        cls.summary = pa.summarise(cls.path)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_key_values(self):
        kv = self.summary["sheets"]["DISCOVERY"]["key_values"]
        self.assertEqual(kv["Impressions"], 12000)
        self.assertEqual(kv["Members reached"], 5400)

    def test_side_by_side_tables_merge_per_post(self):
        post = self.summary["posts"]["https://www.linkedin.com/feed/update/urn:li:share:1"]
        self.assertEqual((post["impressions"], post["engagements"]), (3000, 120))
        self.assertEqual(post["engagement_rate"], 0.04)
        self.assertEqual(post["published"], "2027-01-04")   # Excel serial converted

    def test_daily_series_table(self):
        tables = self.summary["sheets"]["ENGAGEMENT"]["tables"]
        self.assertEqual(len(tables[0]["rows"]), 2)

    def test_markdown_and_cli(self):
        md = pa.to_markdown(self.summary)
        self.assertIn("| 2027-01-04 | 3000 | 120 | 4.0% |", md)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(pa.main([str(self.path), "--json"]), 0)
            self.assertEqual(pa.main([str(Path(self.tmp.name) / "missing.xlsx")]), 2)


class SkillZipTests(unittest.TestCase):
    def test_every_skill_zipped_with_shared_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            built = bz.build(Path(tmp))
            skills = sorted(p.name for p in (REPO / "skills").iterdir() if (p / "SKILL.md").exists())
            self.assertEqual(sorted(z.stem for z in built), skills)
            for z in built:
                names = zipfile.ZipFile(z).namelist()
                self.assertIn(f"{z.stem}/SKILL.md", names)
                self.assertIn(f"{z.stem}/references/shared-rules.md", names)
                self.assertFalse(any("__pycache__" in n for n in names))
            rules = zipfile.ZipFile(built[0]).read(f"{built[0].stem}/references/shared-rules.md").decode()
            self.assertIn("Non-negotiable rules", rules)
            self.assertIn("British English", rules)


if __name__ == "__main__":
    unittest.main()
