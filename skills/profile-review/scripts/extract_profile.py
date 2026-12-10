#!/usr/bin/env python3
"""Profile-review helpers (standard library only).

  extract EXPORT_DIR [--out FILE]
      Turn the owner's LinkedIn data export (Profile.csv, Positions.csv, Skills.csv,
      Education.csv, Certifications.csv) into one markdown file. Private columns
      (address, birth date, postcode, messenger handles, emails, phone numbers)
      are never written.

  lengths PROPOSAL.md
      Check every ```text block under a `### <Field>` heading against LinkedIn's
      field limits: Headline 220, About 2,600, experience description 2,000,
      position title 100. Exit code 1 if anything is over.
"""
from __future__ import annotations

import argparse
import csv
import io
import re
import sys
from pathlib import Path

LIMITS = {"headline": 220, "about": 2600, "experience": 2000, "title": 100}
PRIVATE_COLUMNS = {"address", "birth date", "zip code", "instant messengers", "email address", "phone numbers",
                   "maiden name", "twitter handles"}


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8-sig")
    lines = text.splitlines()
    # Some LinkedIn exports start with a "Notes:" preamble; find the header row.
    start = 0
    for i, line in enumerate(lines[:10]):
        if "," in line and not line.lower().startswith(("notes", '"when')):
            start = i
            break
    reader = csv.DictReader(io.StringIO("\n".join(lines[start:])))
    rows = []
    for row in reader:
        clean = {k.strip(): (v or "").strip() for k, v in row.items() if k and k.strip().lower() not in PRIVATE_COLUMNS}
        if any(clean.values()):
            rows.append(clean)
    return rows


def extract(export_dir: Path) -> str:
    profile = (read_csv(export_dir / "Profile.csv") or [{}])[0]
    positions = read_csv(export_dir / "Positions.csv")
    skills = read_csv(export_dir / "Skills.csv")
    education = read_csv(export_dir / "Education.csv")
    certs = read_csv(export_dir / "Certifications.csv")

    out = ["# Current LinkedIn profile (from data export)", "",
           f"Source: `{export_dir}` · private columns removed", ""]
    name = " ".join(x for x in (profile.get("First Name"), profile.get("Last Name")) if x)
    out += [f"**Name:** {name or 'n/a'}", f"**Industry:** {profile.get('Industry') or 'n/a'}",
            f"**Location:** {profile.get('Geo Location') or 'n/a'}", ""]
    out += ["### Headline", "```text", profile.get("Headline", ""), "```", ""]
    out += ["### About", "```text", profile.get("Summary", ""), "```", ""]
    out.append("## Experience")
    for p in positions:
        dates = f"{p.get('Started On', '?')} – {p.get('Finished On') or 'Present'}"
        out += ["", f"### Experience: {p.get('Title', '?')} — {p.get('Company Name', '?')}",
                f"{dates} · {p.get('Location', '')}".rstrip(" ·"), "```text", p.get("Description", ""), "```"]
    out += ["", "## Skills", ", ".join(s.get("Name", "") for s in skills if s.get("Name")) or "n/a", ""]
    if education:
        out.append("## Education")
        out += [f"- {e.get('School Name', '')}: {e.get('Degree Name', '')} ({e.get('Start Date', '')}–{e.get('End Date', '')})"
                for e in education]
        out.append("")
    if certs:
        out.append("## Certifications")
        out += [f"- {c.get('Name', '')} · {c.get('Authority', '')} ({c.get('Started On', '')})" for c in certs]
        out.append("")
    return "\n".join(out)


def field_kind(heading: str) -> str | None:
    h = heading.lower()
    if h.startswith("headline"):
        return "headline"
    if h.startswith("about"):
        return "about"
    if h.startswith("experience"):
        return "experience"
    return None


def check_lengths(text: str) -> list[tuple[str, str, int, int]]:
    """Return (heading, kind, length, limit) for every checked field."""
    results = []
    for m in re.finditer(r"^###[ \t]+([^\n]+?)[ \t]*\n(?:(?!###|```)[^\n]*\n)*?```text\n(.*?)^```", text, re.MULTILINE | re.DOTALL):
        heading, body = m.group(1), m.group(2).rstrip("\n")
        kind = field_kind(heading)
        if not kind:
            continue
        results.append((heading, kind, len(body), LIMITS[kind]))
        if kind == "experience":
            title = re.sub(r"^experience:\s*", "", heading, flags=re.IGNORECASE).split(" — ")[0]
            results.append((f"{heading} (title)", "title", len(title), LIMITS["title"]))
    return results


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("extract")
    e.add_argument("export_dir", type=Path)
    e.add_argument("--out", type=Path)
    ln = sub.add_parser("lengths")
    ln.add_argument("proposal", type=Path)
    args = ap.parse_args(argv)

    if args.cmd == "extract":
        if not (args.export_dir / "Profile.csv").exists() and not (args.export_dir / "Positions.csv").exists():
            print(f"No Profile.csv or Positions.csv in {args.export_dir}", file=sys.stderr)
            return 2
        md = extract(args.export_dir)
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(md, encoding="utf-8")
            print(f"wrote {args.out}")
        else:
            print(md)
        return 0

    results = check_lengths(args.proposal.read_text(encoding="utf-8"))
    if not results:
        print("no ### Headline / About / Experience fields with ```text blocks found")
        return 1
    over = False
    for heading, kind, n, limit in results:
        flag = "OVER" if n > limit else "ok"
        over |= n > limit
        print(f"{flag:<4} {n:>5}/{limit:<5} {heading}")
    return 1 if over else 0


if __name__ == "__main__":
    sys.exit(main())
