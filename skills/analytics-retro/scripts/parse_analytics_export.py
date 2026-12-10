#!/usr/bin/env python3
"""Read a LinkedIn content-analytics export (.xlsx) without third-party libraries.

The owner downloads it from LinkedIn: Me → Posts & activity / Analytics →
Content → Export (choose the date range). The workbook's sheet names and columns
are not formally documented and may change, so this reader is tolerant:

  * every sheet is read into rows;
  * tables are found by header rows that contain known words (post url, date,
    impressions, engagements, members reached, followers…);
  * side-by-side tables in one sheet (e.g. top posts by engagements | by
    impressions) are split at empty columns;
  * per-post metrics are merged on the post URL.

Usage:
  python3 parse_analytics_export.py EXPORT.xlsx            # markdown summary
  python3 parse_analytics_export.py EXPORT.xlsx --json     # machine-readable
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from datetime import date, timedelta
from pathlib import Path
from xml.etree import ElementTree as ET

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
      "rel": "http://schemas.openxmlformats.org/package/2006/relationships"}
HEADER_WORDS = re.compile(r"post url|post link|publish date|date|impressions|engagements|reactions|comments|"
                          r"reposts|members reached|new followers|followers|clicks|engagement rate", re.IGNORECASE)
METRIC_KEYS = {"impressions": "impressions", "engagements": "engagements", "reactions": "reactions",
               "comments": "comments", "reposts": "reposts", "clicks": "clicks", "members reached": "members_reached",
               "new followers": "new_followers", "engagement rate": "engagement_rate"}


def _col_index(ref: str) -> int:
    letters = re.match(r"[A-Z]+", ref).group(0)
    n = 0
    for ch in letters:
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def read_xlsx(path: Path) -> dict[str, list[list[str]]]:
    with zipfile.ZipFile(path) as z:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", NS):
                shared.append("".join(t.text or "" for t in si.iter(f"{{{NS['m']}}}t")))
        rels = {r.get("Id"): r.get("Target") for r in
                ET.fromstring(z.read("xl/_rels/workbook.xml.rels")).findall("rel:Relationship", NS)}
        sheets: dict[str, list[list[str]]] = {}
        for sh in ET.fromstring(z.read("xl/workbook.xml")).find("m:sheets", NS):
            target = rels[sh.get(f"{{{NS['r']}}}id")].lstrip("/")
            target = target if target.startswith("xl/") else f"xl/{target}"
            rows: list[list[str]] = []
            for row in ET.fromstring(z.read(target)).iter(f"{{{NS['m']}}}row"):
                cells: dict[int, str] = {}
                for c in row.findall("m:c", NS):
                    kind, v = c.get("t"), c.find("m:v", NS)
                    if kind == "s" and v is not None:
                        val = shared[int(v.text)]
                    elif kind == "inlineStr":
                        val = "".join(t.text or "" for t in c.iter(f"{{{NS['m']}}}t"))
                    else:
                        val = v.text if v is not None else ""
                    cells[_col_index(c.get("r"))] = (val or "").strip()
                width = max(cells) + 1 if cells else 0
                rows.append([cells.get(i, "") for i in range(width)])
            sheets[sh.get("name")] = rows
    return sheets


def _is_header(row: list[str]) -> bool:
    hits = [c for c in row if c and HEADER_WORDS.search(c) and len(c) < 40]
    return len(hits) >= 2


def _groups(row: list[str]) -> list[tuple[int, int]]:
    """Column spans of non-empty runs in a header row (side-by-side tables)."""
    spans, start = [], None
    for i, c in enumerate(row + [""]):
        if c and start is None:
            start = i
        elif not c and start is not None:
            spans.append((start, i))
            start = None
    return spans


def _excel_date(value: str) -> str:
    try:
        n = float(value)
    except ValueError:
        return value
    return (date(1899, 12, 30) + timedelta(days=int(n))).isoformat() if 20000 < n < 80000 else value


def _num(value: str):
    try:
        f = float(value.replace(",", ""))
        return int(f) if f.is_integer() else f
    except (ValueError, AttributeError):
        return value


def extract_tables(rows: list[list[str]]) -> list[dict]:
    tables, i = [], 0
    while i < len(rows):
        if not _is_header(rows[i]):
            i += 1
            continue
        header = rows[i]
        for a, b in _groups(header):
            cols = [h.strip() for h in header[a:b]]
            records = []
            for r in rows[i + 1:]:
                seg = (r + [""] * b)[a:b]
                if not any(seg) or _is_header(r):
                    break
                rec = {}
                for h, v in zip(cols, seg):
                    rec[h] = _excel_date(v) if "date" in h.lower() else _num(v)
                records.append(rec)
            if records:
                tables.append({"columns": cols, "rows": records})
        i += 1
    return tables


def key_values(rows: list[list[str]]) -> dict[str, object]:
    """Two-cell 'label | value' rows, as in the overview/discovery sheet."""
    out = {}
    for r in rows:
        cells = [c for c in r if c]
        if len(cells) == 2 and not _is_header(r) and isinstance(_num(cells[1]), (int, float)):
            out[cells[0]] = _num(cells[1])
    return out


def summarise(path: Path) -> dict:
    sheets = read_xlsx(path)
    result = {"file": path.name, "sheets": {}, "posts": {}}
    for name, rows in sheets.items():
        tables = extract_tables(rows)
        result["sheets"][name] = {"key_values": key_values(rows), "tables": tables}
        for t in tables:
            url_col = next((c for c in t["columns"] if re.search(r"post (url|link)", c, re.I)), None)
            if not url_col:
                continue
            for rec in t["rows"]:
                url = str(rec.get(url_col, "")).strip()
                if not url:
                    continue
                post = result["posts"].setdefault(url, {"url": url})
                for col, val in rec.items():
                    low = col.lower()
                    if "date" in low:
                        post.setdefault("published", val)
                    for word, key in METRIC_KEYS.items():
                        if word in low and isinstance(val, (int, float)):
                            post[key] = val
    for post in result["posts"].values():
        if post.get("impressions") and "engagements" in post and "engagement_rate" not in post:
            post["engagement_rate"] = round(post["engagements"] / post["impressions"], 4)
    return result


def to_markdown(summary: dict) -> str:
    lines = [f"# LinkedIn analytics export: {summary['file']}", ""]
    for name, sheet in summary["sheets"].items():
        if sheet["key_values"]:
            lines.append(f"## {name}")
            lines += [f"- {k}: {v}" for k, v in sheet["key_values"].items()]
            lines.append("")
    posts = sorted(summary["posts"].values(), key=lambda p: p.get("impressions", 0), reverse=True)
    if posts:
        lines += ["## Posts", "", "| Published | Impressions | Engagements | Eng. rate | URL |",
                  "|---|---:|---:|---:|---|"]
        for p in posts:
            rate = p.get("engagement_rate")
            lines.append(f"| {p.get('published', 'n/a')} | {p.get('impressions', 'n/a')} | "
                         f"{p.get('engagements', 'n/a')} | {f'{rate:.1%}' if isinstance(rate, float) else 'n/a'} | {p['url']} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("xlsx", type=Path)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    if not args.xlsx.exists():
        print(f"Not found: {args.xlsx}", file=sys.stderr)
        return 2
    try:
        summary = summarise(args.xlsx)
    except (zipfile.BadZipFile, KeyError, ET.ParseError) as exc:
        print(f"Could not read {args.xlsx} as an .xlsx workbook: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(summary, indent=2, ensure_ascii=False) if args.json else to_markdown(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
