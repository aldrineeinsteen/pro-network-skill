#!/usr/bin/env python3
"""Check that skills and commands follow the module contract in CLAUDE.md §13.

- Every skills/<name>/SKILL.md has YAML frontmatter with `name` (= folder) and `description`.
- Every SKILL.md has the required sections.
- Every LinkedIn publishing command a skill mentions also appears in its "Needs approval" section.
- No third-party LinkedIn tool (Taplio) is referenced anywhere in skills, commands, CLAUDE.md or README.
- Every commands/*.md has a description and routes to skills that exist.
- The plugin manifests are valid JSON.

Exit code 0 when everything passes. Standard library only.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = "pro-network-skill"
REQUIRED_SECTIONS = ["Trigger", "Inputs", "Tools used", "Needs approval", "Procedure", "Outputs", "Guardrails"]
WRITE_ACTIONS = ["linkedin.py approve", "linkedin.py post", "linkedin.py publish-due"]
BANNED = re.compile(r"taplio|search_inspiration|commit_comment_draft|send_connection_request|create_comment_draft|"
                    r"find_posts_to_comment|find_comments_to_reply|get_analytics_overview|schedule_draft", re.IGNORECASE)


def frontmatter(text: str) -> dict[str, str] | None:
    m = re.match(r"^---\n(.*?)\n---\n", text, re.DOTALL)
    if not m:
        return None
    fields = {}
    for line in m.group(1).splitlines():
        if ":" in line and not line.startswith((" ", "\t")):
            key, value = line.split(":", 1)
            fields[key.strip()] = value.strip().strip('"')
    return fields


def section(text: str, title: str) -> str:
    m = re.search(rf"^## {re.escape(title)}\b.*?$(.*?)(?=^## |\Z)", text, re.DOTALL | re.MULTILINE)
    return m.group(1) if m else ""


def check_skills(errors: list[str]) -> set[str]:
    names = set()
    for skill_md in sorted((ROOT / "skills").glob("*/SKILL.md")):
        folder = skill_md.parent.name
        rel = skill_md.relative_to(ROOT)
        text = skill_md.read_text(encoding="utf-8")
        fm = frontmatter(text)
        if fm is None:
            errors.append(f"{rel}: missing YAML frontmatter")
            continue
        if fm.get("name") != folder:
            errors.append(f"{rel}: frontmatter name {fm.get('name')!r} != folder {folder!r}")
        desc = fm.get("description", "")
        if len(desc) < 40:
            errors.append(f"{rel}: description missing or too short")
        if len(desc) > 1024:
            errors.append(f"{rel}: description over 1024 characters")
        for title in REQUIRED_SECTIONS:
            if not re.search(rf"^## {re.escape(title)}\b", text, re.MULTILINE):
                errors.append(f"{rel}: missing section '## {title}'")
        approval = section(text, "Needs approval")
        for tool in WRITE_ACTIONS:
            if tool in text and tool not in approval:
                errors.append(f"{rel}: write-action `{tool}` used but not listed under 'Needs approval'")
        names.add(folder)
    return names


def check_commands(errors: list[str], skills: set[str]) -> int:
    count = 0
    for cmd in sorted((ROOT / "commands").glob("*.md")):
        count += 1
        rel = cmd.relative_to(ROOT)
        text = cmd.read_text(encoding="utf-8")
        fm = frontmatter(text)
        if not fm or not fm.get("description"):
            errors.append(f"{rel}: missing frontmatter description")
        refs = set(re.findall(rf"{PLUGIN}:([a-z0-9-]+)", text))
        skill_refs = {r for r in refs if (ROOT / "skills" / r).is_dir() or (ROOT / "commands" / f"{r}.md").exists()}
        if not refs:
            errors.append(f"{rel}: does not route to any `{PLUGIN}:<skill>`")
        for r in refs - skill_refs:
            errors.append(f"{rel}: references unknown skill or command `{PLUGIN}:{r}`")
    return count


def check_banned(errors: list[str]) -> None:
    files = [*ROOT.glob("skills/**/*.md"), *ROOT.glob("skills/**/*.py"), *ROOT.glob("commands/*.md"),
             ROOT / "CLAUDE.md", ROOT / "README.md", *ROOT.glob(".claude-plugin/*.json")]
    for f in files:
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if BANNED.search(line):
                errors.append(f"{f.relative_to(ROOT)}:{n}: third-party LinkedIn tool reference: {line.strip()[:80]}")


def check_manifests(errors: list[str]) -> None:
    for name in ("plugin.json", "marketplace.json"):
        path = ROOT / ".claude-plugin" / name
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f".claude-plugin/{name}: {exc}")
            continue
        if data.get("name") != PLUGIN:
            errors.append(f".claude-plugin/{name}: name should be {PLUGIN!r}")


def main() -> int:
    errors: list[str] = []
    skills = check_skills(errors)
    n_cmds = check_commands(errors, skills)
    check_manifests(errors)
    check_banned(errors)
    if errors:
        print("FAIL")
        for e in errors:
            print(f"  - {e}")
        return 1
    print(f"OK: {len(skills)} skills, {n_cmds} commands, manifests valid")
    return 0


if __name__ == "__main__":
    sys.exit(main())
