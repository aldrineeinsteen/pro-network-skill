#!/usr/bin/env python3
"""Sync private state between this public workspace and a private git repo.

Used by the Daily Run when it runs as a cloud scheduled task: the cloud copy
of this repo has no git-ignored files, so `pull` restores them from a private
repo at the start of the run and `push` saves them back at the end.

    python3 scripts/state_sync.py pull     # clone/update private repo, copy files in
    python3 scripts/state_sync.py push     # copy files out, commit, push
    python3 scripts/state_sync.py status   # show what would sync

Settings (environment variables override config/preferences.yaml `state:`):
    PRO_NETWORK_STATE_REPO  git URL of the PRIVATE repo
    PRO_NETWORK_STATE_DIR   where to clone it (default: ../pro-network-private)

Safety: push refuses if the state repo is this workspace's own remote, or if
`gh` reports that it is not private. Standard library only.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(os.environ.get("PRO_NETWORK_ROOT", Path(__file__).resolve().parents[1]))

# Files and folders that never go in the public repo but the Daily Run needs.
# The CV and the LinkedIn data export are deliberately NOT synced: only on-demand
# commands use them, and they stay on the owner's machine. The LinkedIn API token
# (.env) is never synced: cloud runs read it from environment secrets.
SYNC_FILES = ["config/profile.md", "data/jobs.csv", "data/connections-pipeline.csv", "data/linkedin-posts.jsonl"]
SYNC_DIRS = {"data/messages": "*.md", "logs": "*.md", "data/cv/tailored": "*.md", "data/engagement": "*.md",
             "data/linkedin-analytics": "*.xlsx"}


def read_state_settings() -> tuple[str, Path]:
    repo, state_dir = "", ""
    prefs = ROOT / "config" / "preferences.yaml"
    if prefs.exists():
        block = re.search(r"^state:\n((?:[ \t]+.*\n?)*)", prefs.read_text(encoding="utf-8"), re.MULTILINE)
        if block:
            for key, val in re.findall(r"^[ \t]+(\w+):[ \t]*\"?([^\"#\n]*)\"?", block.group(1), re.MULTILINE):
                if key == "repo":
                    repo = val.strip()
                elif key == "dir":
                    state_dir = val.strip()
    repo = os.environ.get("PRO_NETWORK_STATE_REPO", repo)
    state_dir = os.environ.get("PRO_NETWORK_STATE_DIR", state_dir) or "../pro-network-private"
    path = Path(state_dir)
    return repo, (path if path.is_absolute() else (ROOT / path).resolve())


def git(*args: str, cwd: Path, check: bool = True) -> str:
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if check and result.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed in {cwd}:\n{result.stderr.strip()}")
    return result.stdout.strip()


def _norm_remote(url: str) -> str:
    url = url.strip().removesuffix(".git").lower()
    return re.sub(r"^(https?://|git@)([^/:]+)[/:]", r"\2/", url)


def safety_check(state_dir: Path) -> None:
    state_remote = git("remote", "get-url", "origin", cwd=state_dir, check=False)
    public_remote = git("remote", "get-url", "origin", cwd=ROOT, check=False)
    if state_remote and public_remote and _norm_remote(state_remote) == _norm_remote(public_remote):
        raise SystemExit("Refusing: the state repo is this workspace's own (public) remote.")
    if shutil.which("gh") and state_remote:
        res = subprocess.run(["gh", "repo", "view", state_remote, "--json", "visibility", "-q", ".visibility"],
                             capture_output=True, text=True)
        if res.returncode == 0 and res.stdout.strip() and res.stdout.strip().upper() != "PRIVATE":
            raise SystemExit(f"Refusing: state repo visibility is {res.stdout.strip()}, not PRIVATE.")


def pairs(src_root: Path, dst_root: Path):
    for rel in SYNC_FILES:
        yield src_root / rel, dst_root / rel
    for rel, pattern in SYNC_DIRS.items():
        for f in sorted((src_root / rel).glob(pattern)):
            yield f, dst_root / rel / f.name


def copy_all(src_root: Path, dst_root: Path) -> list[str]:
    copied = []
    for src, dst in pairs(src_root, dst_root):
        if not src.is_file():
            continue
        if dst.exists() and dst.read_bytes() == src.read_bytes():
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        copied.append(str(dst.relative_to(dst_root)))
    return copied


def ensure_ignored(paths: list[str]) -> None:
    """Every synced path must be git-ignored in the public workspace."""
    for rel in paths:
        if subprocess.run(["git", "check-ignore", "-q", rel], cwd=ROOT).returncode != 0:
            raise SystemExit(f"Refusing: {rel} is not git-ignored in the public repo. Fix .gitignore first.")


def cmd_pull(repo: str, state_dir: Path) -> None:
    if not (state_dir / ".git").exists():
        if not repo:
            raise SystemExit("No state repo configured. Set PRO_NETWORK_STATE_REPO or state.repo in preferences.yaml.")
        state_dir.parent.mkdir(parents=True, exist_ok=True)
        git("clone", "--quiet", repo, str(state_dir), cwd=state_dir.parent)
    elif git("remote", cwd=state_dir):
        git("pull", "--quiet", "--ff-only", cwd=state_dir)
    copied = copy_all(state_dir, ROOT)
    ensure_ignored(copied)
    print(f"pull: {len(copied)} file(s) restored from {state_dir}")
    for c in copied:
        print(f"  {c}")


def cmd_push(state_dir: Path) -> None:
    if not (state_dir / ".git").exists():
        raise SystemExit(f"No state repo at {state_dir}. Run `pull` first.")
    safety_check(state_dir)
    copied = copy_all(ROOT, state_dir)
    git("add", "-A", cwd=state_dir)
    if not git("status", "--porcelain", cwd=state_dir):
        print("push: nothing to save")
        return
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    git("commit", "--quiet", "-m", f"state: daily run {stamp}", cwd=state_dir)
    if git("remote", cwd=state_dir):
        git("push", "--quiet", cwd=state_dir)
    print(f"push: {len(copied)} file(s) saved to {state_dir}")
    for c in copied:
        print(f"  {c}")


def cmd_status(repo: str, state_dir: Path) -> None:
    print(f"workspace: {ROOT}\nstate repo: {repo or '(not set)'}\nstate dir: {state_dir}"
          f" ({'present' if (state_dir / '.git').exists() else 'missing'})")
    for src, dst in pairs(ROOT, state_dir):
        if src.is_file():
            same = dst.exists() and dst.read_bytes() == src.read_bytes()
            print(f"  {'=' if same else '>'} {src.relative_to(ROOT)}")


def main(argv: list[str]) -> int:
    if len(argv) != 1 or argv[0] not in {"pull", "push", "status"}:
        print(__doc__)
        return 2
    repo, state_dir = read_state_settings()
    {"pull": lambda: cmd_pull(repo, state_dir),
     "push": lambda: cmd_push(state_dir),
     "status": lambda: cmd_status(repo, state_dir)}[argv[0]]()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
