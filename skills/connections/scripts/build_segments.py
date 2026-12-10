#!/usr/bin/env python3
"""Build audiences/segments.md from a LinkedIn Connections.csv export.

Writes aggregates only: no names, emails or profile URLs ever leave the input
file. Standard library only (Python 3.9+).

Usage:
    python3 build_segments.py --input data/linkedin-export/Connections.csv \
                              --output audiences/segments.md
"""
from __future__ import annotations

import argparse
import csv
import io
import re
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

# Minimum group sizes before a title or company is written to the report, so
# that a single row can never be singled out from the aggregate.
MIN_TITLE_COUNT = 2
MIN_COMPANY_COUNT = 3


def _rx(*words: str) -> re.Pattern:
    return re.compile(r"\b(?:" + "|".join(words) + r")\b", re.IGNORECASE)


# --- Function (ordered: first match wins) ---------------------------------
FUNCTION_RULES: list[tuple[str, re.Pattern]] = [
    ("Talent/Recruiting", _rx(r"recruit\w*", r"talent", r"headhunt\w*", r"resourcing", r"hiring", r"sourcer")),
    ("Risk/Compliance", _rx(r"risk", r"compliance", r"audit\w*", r"governance", r"regulatory", r"model validation",
                            r"controls?", r"aml", r"kyc", r"financial crime", r"assurance")),
    ("Architecture", _rx(r"architect\w*")),
    ("Data/AI", _rx(r"data", r"machine learning", r"ml", r"ai", r"artificial intelligence", r"analytics",
                    r"scientist", r"mlops", r"genai", r"llm", r"bi")),
    ("Engineering", _rx(r"engineer\w*", r"developer", r"devops", r"sre", r"software", r"platform", r"programmer",
                        r"tech lead", r"technical lead", r"cloud", r"infrastructure", r"devsecops", r"security")),
    ("Product", _rx(r"product", r"product owner", r"delivery", r"programme", r"program", r"project")),
    ("Executive", _rx(r"ceo", r"cto", r"cio", r"coo", r"cfo", r"cdo", r"cdao", r"caio", r"cro", r"ciso", r"chief",
                      r"president", r"managing director", r"general manager", r"board", r"non-executive")),
    ("Sales/Consulting", _rx(r"consult\w*", r"sales", r"account", r"business development", r"advis\w*", r"presales",
                             r"pre-sales", r"partner", r"client", r"customer success", r"strategist")),
]

# --- Seniority (ordered) --------------------------------------------------
SENIORITY_RULES: list[tuple[str, re.Pattern]] = [
    ("Founder", _rx(r"founder", r"co-founder", r"cofounder")),
    ("C-level", _rx(r"chief", r"ceo", r"cto", r"cio", r"coo", r"cfo", r"cdo", r"cdao", r"caio", r"cro", r"ciso",
                    r"president")),
    # "Partner" is senior only on its own: "Talent Partner", "Business Partner" etc. are IC titles.
    ("Head/Director", _rx(r"head", r"director", r"vp", r"vice president", r"svp", r"evp", r"managing director",
                          r"(?<!talent )(?<!acquisition )(?<!business )(?<!hr )(?<!people )(?<!client )"
                          r"(?<!account )(?<!delivery )(?<!success )partner",
                          r"general manager")),
    ("Manager", _rx(r"manager", r"management")),
    ("Lead", _rx(r"lead", r"principal", r"staff", r"distinguished", r"fellow")),
]
DEFAULT_SENIORITY = "IC"

# --- Sector (ordered: insurer before bank so "Lloyd's" ≠ "Lloyds") ---------
SECTOR_RULES: list[tuple[str, re.Pattern]] = [
    ("Insurer", re.compile(r"lloyd's|\b(?:insurance|insurer|assurance|reinsurance|aviva|axa|allianz|zurich|"
                           r"legal & general|legal and general|prudential|admiral|direct line|hiscox|beazley|"
                           r"swiss re|munich re|phoenix group)\b", re.IGNORECASE)),
    ("FinTech", _rx(r"fintech", r"monzo", r"starling", r"revolut", r"wise", r"transferwise", r"stripe", r"klarna",
                    r"checkout\.com", r"gocardless", r"zopa", r"oaknorth", r"adyen", r"paypal", r"square", r"block",
                    r"payments?", r"\w*pay", r"chase uk", r"tide", r"atom bank", r"funding circle", r"plaid",
                    r"truelayer", r"thought machine", r"10x banking", r"mambu")),
    ("Bank/Building Society", _rx(r"bank\w*", r"building society", r"barclays", r"hsbc", r"lloyds", r"natwest",
                                  r"santander", r"nationwide", r"standard chartered", r"jpmorgan", r"j\.p\. morgan",
                                  r"jp morgan", r"citi", r"citigroup", r"goldman sachs", r"morgan stanley", r"ubs",
                                  r"bnp paribas", r"ing", r"rbs", r"tsb", r"virgin money", r"skipton",
                                  r"credit suisse", r"halifax", r"nab", r"commerzbank", r"societe generale",
                                  r"société générale", r"rabobank", r"abn amro", r"nordea", r"danske")),
    ("Consultancy/SI", _rx(r"consult\w*", r"accenture", r"deloitte", r"pwc", r"kpmg", r"ey", r"ernst & young",
                           r"capgemini", r"infosys", r"tcs", r"tata consultancy", r"wipro", r"cognizant", r"hcl\w*",
                           r"mckinsey", r"bcg", r"boston consulting", r"bain", r"thoughtworks", r"publicis sapient",
                           r"kainos", r"endava", r"globant", r"epam", r"ntt data", r"fujitsu", r"atos", r"sopra steria",
                           r"baringa", r"oliver wyman", r"advisory", r"partners")),
    ("Cloud/Vendor", _rx(r"microsoft", r"google", r"alphabet", r"amazon", r"aws", r"oracle", r"salesforce", r"ibm",
                         r"snowflake", r"databricks", r"sap", r"servicenow", r"nvidia", r"openai", r"anthropic",
                         r"red hat", r"mongodb", r"elastic", r"confluent", r"cloudera", r"informatica", r"palantir",
                         r"workday", r"temenos", r"finastra", r"fis", r"fiserv", r"software", r"technologies",
                         r"labs", r"cloud")),
]
DEFAULT_SECTOR = "Other"
FINANCE_SECTORS = {"Bank/Building Society", "FinTech", "Insurer"}

# --- Segments (ordered: first matching rule wins) -------------------------
SEGMENT_ORDER = [
    "Talent partners",
    "Risk, compliance & governance",
    "Banking tech leaders",
    "Data & AI practitioners",
    "Architects & engineers",
    "Consulting peers",
    "Broad network",
]

SEGMENT_NARRATIVES = {
    "Banking tech leaders": {
        "pains": "Pilots that never reach production; regulator and audit scrutiny of AI; legacy estates; cost pressure; skills gaps.",
        "goals": "Ship AI safely at scale; show measurable value; keep the regulator and the board comfortable.",
        "vocabulary": "time to production, operating model, risk appetite, business case, build vs buy, accountability (SM&CR).",
        "engages_with": "Contrarian takes, frameworks, cost and risk trade-offs, recap checklists.",
        "pillars": "1 Agentic AI architecture · 2 AI in regulated finance · 4 Architecture leadership",
    },
    "Architects & engineers": {
        "pains": "Vague requirements for agents; integration with core systems; non-functional requirements; tool sprawl.",
        "goals": "Reference designs that survive review; sound patterns; career growth into principal/chief roles.",
        "vocabulary": "patterns, layers, interfaces, latency, idempotency, orchestration, guardrails, observability.",
        "engages_with": "Architecture breakdowns, carousels, comparisons, how-tos.",
        "pillars": "1 Agentic AI architecture · 3 Data foundations · 5 Career & craft",
    },
    "Data & AI practitioners": {
        "pains": "Data quality; evaluation of LLM/agent output; moving from notebook to production; governance friction.",
        "goals": "Reliable pipelines, good evals, a credible path to production, recognition of their work.",
        "vocabulary": "RAG, vector store, embeddings, evals, drift, lineage, feature store, lakehouse, MLOps.",
        "engages_with": "How-tos, stack comparisons, evaluation frameworks, data takes.",
        "pillars": "3 Data foundations · 1 Agentic AI architecture · 2 AI in regulated finance",
    },
    "Risk, compliance & governance": {
        "pains": "Opaque models; unclear accountability for agent actions; keeping up with the EU AI Act and model risk rules.",
        "goals": "Evidence that controls work; clear model inventory and validation; explainable decisions.",
        "vocabulary": "controls, evidence, model inventory, validation, accountability, explainability, three lines of defence.",
        "engages_with": "Frameworks, human-in-the-loop patterns, plain-English rule explainers. Avoid engineering jargon.",
        "pillars": "2 AI in regulated finance · 4 Architecture leadership",
    },
    "Talent partners": {
        "pains": "Finding architects who combine AI depth with regulated-industry experience; separating signal from hype.",
        "goals": "Credible candidates with clear seniority, scope and outcomes.",
        "vocabulary": "scope, seniority, day rate, IR35, notice period, leadership, stakeholder management.",
        "engages_with": "Lessons lists, recap posts, career posts, clear statements of focus.",
        "pillars": "4 Architecture leadership · 5 Career & craft",
    },
    "Consulting peers": {
        "pains": "Differentiating offers; delivery risk on AI programmes; keeping skills current.",
        "goals": "Repeatable accelerators, client credibility, partnerships.",
        "vocabulary": "accelerator, delivery, engagement, roadmap, maturity model, operating model.",
        "engages_with": "Frameworks, maturity models, comparisons, lessons lists.",
        "pillars": "1 Agentic AI architecture · 4 Architecture leadership",
    },
    "Broad network": {
        "pains": "Mixed; mostly understanding what AI means for their own role.",
        "goals": "Practical takeaways and career relevance.",
        "vocabulary": "plain English, outcomes, examples.",
        "engages_with": "Stories, lessons lists, question-led posts.",
        "pillars": "4 Architecture leadership · 5 Career & craft",
    },
}


@dataclass(frozen=True)
class Classified:
    title: str
    company: str
    function: str
    seniority: str
    sector: str
    segment: str
    connected_year: int | None


def classify_function(position: str) -> str:
    for label, rx in FUNCTION_RULES:
        if rx.search(position or ""):
            return label
    return "Other"


def classify_seniority(position: str) -> str:
    for label, rx in SENIORITY_RULES:
        if rx.search(position or ""):
            return label
    return DEFAULT_SENIORITY


def classify_sector(company: str) -> str:
    for label, rx in SECTOR_RULES:
        if rx.search(company or ""):
            return label
    return DEFAULT_SECTOR


def assign_segment(function: str, seniority: str, sector: str) -> str:
    if function == "Talent/Recruiting":
        return "Talent partners"
    if function == "Risk/Compliance":
        return "Risk, compliance & governance"
    if (sector in FINANCE_SECTORS
            and seniority in {"Head/Director", "C-level", "Founder"}
            and function in {"Architecture", "Engineering", "Data/AI", "Executive", "Product"}):
        return "Banking tech leaders"
    if function == "Data/AI":
        return "Data & AI practitioners"
    if function in {"Architecture", "Engineering"}:
        return "Architects & engineers"
    if sector == "Consultancy/SI" or function == "Sales/Consulting":
        return "Consulting peers"
    return "Broad network"


def _parse_year(value: str) -> int | None:
    value = (value or "").strip()
    for fmt in ("%d %b %Y", "%d %B %Y", "%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(value, fmt).year
        except ValueError:
            continue
    return None


def _normalise_title(title: str) -> str:
    title = re.sub(r"\s+", " ", (title or "").strip())
    return title.title() if title.isupper() or title.islower() else title


def load_rows(text: str) -> list[dict]:
    """Parse the export, skipping LinkedIn's 'Notes:' preamble before the header."""
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if line.lstrip("﻿").startswith("First Name")), None)
    if start is None:
        raise ValueError("Could not find the 'First Name,...' header row. Is this a LinkedIn Connections.csv?")
    reader = csv.DictReader(io.StringIO("\n".join(lines[start:])))
    reader.fieldnames = [f.lstrip("﻿").strip() for f in (reader.fieldnames or [])]
    missing = {"Company", "Position"} - set(reader.fieldnames)
    if missing:
        raise ValueError(f"Export is missing columns: {', '.join(sorted(missing))}")
    return [row for row in reader if any((v or "").strip() for v in row.values())]


def classify_rows(rows: list[dict]) -> list[Classified]:
    out = []
    for row in rows:
        title = _normalise_title(row.get("Position", ""))
        company = (row.get("Company") or "").strip()
        function = classify_function(title)
        seniority = classify_seniority(title)
        sector = classify_sector(company)
        out.append(Classified(
            title=title,
            company=company,
            function=function,
            seniority=seniority,
            sector=sector,
            segment=assign_segment(function, seniority, sector),
            connected_year=_parse_year(row.get("Connected On", "")),
        ))
    return out


def _pct(n: int, total: int) -> str:
    return f"{(100.0 * n / total):.1f}%" if total else "0.0%"


def _counter_table(counter: Counter, total: int, header: str, min_count: int = 1, limit: int | None = None) -> list[str]:
    lines = [f"| {header} | Count | Share |", "|---|---:|---:|"]
    for key, n in counter.most_common(limit):
        if n < min_count:
            continue
        lines.append(f"| {key or '(blank)'} | {n} | {_pct(n, total)} |")
    return lines


def build_report(people: list[Classified], today: date | None = None, source_name: str = "Connections.csv") -> str:
    today = today or date.today()
    total = len(people)
    seg_counts = Counter(p.segment for p in people)
    unclassified = sum(1 for p in people if p.function == "Other")

    md: list[str] = [
        "# Audience segments",
        "",
        f"Generated {today.isoformat()} by `skills/connections/scripts/build_segments.py` from `{source_name}`.",
        "Aggregates only: no names, emails or profile URLs. Titles appear only when ≥ "
        f"{MIN_TITLE_COUNT} people share them; companies only when ≥ {MIN_COMPANY_COUNT}.",
        "Narrative fields (pains, goals, vocabulary, engages with, pillars) are defaults: refine them with evidence and mark the edits.",
        "",
        f"**Network size:** {total} · **Unclassified function:** {unclassified} ({_pct(unclassified, total)})",
        "",
        "## Segments at a glance",
        "",
        "| Segment | Size | Share of network |",
        "|---|---:|---:|",
    ]
    for seg in SEGMENT_ORDER:
        md.append(f"| {seg} | {seg_counts.get(seg, 0)} | {_pct(seg_counts.get(seg, 0), total)} |")
    md.append("")

    for seg in SEGMENT_ORDER:
        members = [p for p in people if p.segment == seg]
        if not members:
            continue
        n = len(members)
        narrative = SEGMENT_NARRATIVES[seg]
        titles = Counter(p.title for p in members if p.title)
        common_titles = [f"{t} ({c})" for t, c in titles.most_common(8) if c >= MIN_TITLE_COUNT]
        sectors = Counter(p.sector for p in members)
        seniority = Counter(p.seniority for p in members)
        md += [
            f"## {seg}",
            "",
            f"- **Size:** {n} ({_pct(n, total)} of network)",
            f"- **Typical titles:** {', '.join(common_titles) if common_titles else 'no title shared by ≥ ' + str(MIN_TITLE_COUNT) + ' people'}",
            f"- **Seniority mix:** {', '.join(f'{k} {_pct(v, n)}' for k, v in seniority.most_common())}",
            f"- **Sector mix:** {', '.join(f'{k} {_pct(v, n)}' for k, v in sectors.most_common())}",
            f"- **Pains:** {narrative['pains']}",
            f"- **Goals:** {narrative['goals']}",
            f"- **Vocabulary:** {narrative['vocabulary']}",
            f"- **Engages with:** {narrative['engages_with']}",
            f"- **Pillars that serve them:** {narrative['pillars']}",
            "",
        ]

    md += ["## Function × seniority", ""]
    seniorities = ["IC", "Lead", "Manager", "Head/Director", "C-level", "Founder"]
    functions = [label for label, _ in FUNCTION_RULES] + ["Other"]
    md.append("| Function | " + " | ".join(seniorities) + " | Total |")
    md.append("|---|" + "---:|" * (len(seniorities) + 1))
    for fn in functions:
        row = [sum(1 for p in people if p.function == fn and p.seniority == s) for s in seniorities]
        if sum(row):
            md.append(f"| {fn} | " + " | ".join(str(x) for x in row) + f" | {sum(row)} |")
    md.append("")

    md += ["## Sector mix", ""]
    md += _counter_table(Counter(p.sector for p in people), total, "Sector")
    md.append("")

    companies = Counter(p.company for p in people if p.company)
    frequent = [(c, n) for c, n in companies.most_common(15) if n >= MIN_COMPANY_COUNT]
    md += [f"## Companies with ≥ {MIN_COMPANY_COUNT} connections", ""]
    if frequent:
        md += ["| Company | Count | Sector |", "|---|---:|---|"]
        md += [f"| {c} | {n} | {classify_sector(c)} |" for c, n in frequent]
    else:
        md.append("None yet.")
    md.append("")

    years = Counter(p.connected_year for p in people if p.connected_year)
    md += ["## Connections added by year", ""]
    if years:
        md += ["| Year | Added |", "|---|---:|"]
        md += [f"| {y} | {years[y]} |" for y in sorted(years)]
    else:
        md.append("No parsable 'Connected On' dates.")
    md.append("")
    return "\n".join(md)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", default="data/linkedin-export/Connections.csv", type=Path)
    parser.add_argument("--output", default="audiences/segments.md", type=Path)
    args = parser.parse_args(argv)

    if not args.input.exists():
        print(f"Input not found: {args.input}. Download your LinkedIn data export "
              "(Settings → Data privacy → Get a copy of your data) and save Connections.csv there.",
              file=sys.stderr)
        return 2
    try:
        rows = load_rows(args.input.read_text(encoding="utf-8-sig"))
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    people = classify_rows(rows)
    report = build_report(people, source_name=args.input.name)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(report, encoding="utf-8")

    seg_counts = Counter(p.segment for p in people)
    unclassified = sum(1 for p in people if p.function == "Other")
    print(f"Wrote {args.output} from {len(people)} connections.")
    for seg in SEGMENT_ORDER:
        print(f"  {seg}: {seg_counts.get(seg, 0)}")
    print(f"  Unclassified function: {unclassified} ({_pct(unclassified, len(people))})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
