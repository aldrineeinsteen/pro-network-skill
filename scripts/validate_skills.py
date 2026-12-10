#!/usr/bin/env python3
"""Check that skills and commands follow the module contract in CLAUDE.md §13.

- Every skills/<name>/SKILL.md has YAML frontmatter with `name` (= folder) and `description`.
- Every SKILL.md has the required sections.
- Every Taplio write-action a skill mentions also appears in its "Needs approval" section.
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
WRITE_ACTIONS = ["publish_draft", "schedule_draft", "commit_comment_draft", "like_post", "send_connection_request"]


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
    if errors:
        print("FAIL")
        for e in errors:
            print(f"  - {e}")
        return 1
    print(f"OK: {len(skills)} skills, {n_cmds} commands, manifests valid")
    return 0


if __name__ == "__main__":
    sys.exit(main())
