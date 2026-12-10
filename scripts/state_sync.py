#!/usr/bin/env python3
"""Sync private state between this public workspace and a private git repo.

Used by the Daily Run when it runs as a cloud scheduled task: the cloud copy
of this repo has no git-ignored files, so `pull` restores them from a private
repo at the start of the run and `push` saves them back at the end.

    python3 scripts/state_sync.py pull     # clone/update private repo, copy files in
    python3 scripts/state_sync.py push     # copy files out, commit, push
    python3 scripts/state_sync.py status   # show what would sync

It also carries the LinkedIn session, so you sign in once for all devices:
`pull` decrypts it into this device's .env, `push` saves a newer one back
(see secret_vault.py). Set up and manage it with:

    python3 scripts/state_sync.py secrets init          # first device: create the vault key
    python3 scripts/state_sync.py secrets show-key --copy   # copy the key to the clipboard
    python3 scripts/state_sync.py secrets import-key --paste  # other devices: store the key
    python3 scripts/state_sync.py secrets pull|push|status

Settings (environment variables override config/preferences.yaml `state:`):
    PRO_NETWORK_STATE_REPO  git URL of the PRIVATE repo
    PRO_NETWORK_STATE_DIR   where to clone it (default: ../pro-network-private)
    If that folder has no clone, an existing clone of the same repo next to this
    workspace or in the home folder is used (a cloud task's attached repository).

    PRO_NETWORK_SECRETS_KEY vault key (cloud runs; devices use the Keychain or a key file)

Safety: push refuses if the state repo is this workspace's own remote, or if
`gh` reports that it is not private. The session is only ever stored encrypted.
Standard library only.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import secret_vault as vault  # noqa: E402

ROOT = Path(os.environ.get("PRO_NETWORK_ROOT", Path(__file__).resolve().parents[1]))

# Files and folders that never go in the public repo but the Daily Run needs.
# The CV and the LinkedIn data export are deliberately NOT synced: only on-demand
# commands use them, and they stay on the owner's machine. The LinkedIn session in
# .env is never copied as-is: it travels only encrypted, as secrets/linkedin.env.enc.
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
    explicit = os.environ.get("PRO_NETWORK_STATE_DIR")
    path = Path(explicit or state_dir or "../pro-network-private")
    path = path if path.is_absolute() else (ROOT / path).resolve()
    if not explicit and repo and not (path / ".git").exists():
        # A cloud scheduled task clones each attached repository itself, somewhere
        # undocumented: use that clone rather than making a second one.
        path = find_attached_clone(repo) or path
    return repo, path


def _repo_slug(url: str) -> str:
    """'owner/repo' from any git URL or path: https, ssh, a local proxy or a bare path."""
    parts = [p for p in re.split(r"[/:]", url.strip().lower().removesuffix("/").removesuffix(".git")) if p]
    return "/".join(parts[-2:])


def find_attached_clone(repo: str) -> Path | None:
    """A git checkout of `repo` next to this workspace, in the home folder, or next to the cwd."""
    want = _repo_slug(repo)
    seen: set[Path] = set()
    for base in (ROOT.parent, Path.home(), Path.cwd().parent):
        if base in seen or not base.is_dir():
            continue
        seen.add(base)
        try:
            children = sorted(c for c in base.iterdir() if (c / ".git").exists() and c.resolve() != ROOT.resolve())
        except OSError:
            continue
        for child in children:
            origin = git("remote", "get-url", "origin", cwd=child, check=False)
            if origin and _repo_slug(origin) == want:
                return child
    return None


def git(*args: str, cwd: Path, check: bool = True) -> str:
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if check and result.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed in {cwd}:\n{result.stderr.strip()}")
    return result.stdout.strip()


def safety_check(state_dir: Path) -> None:
    state_remote = git("remote", "get-url", "origin", cwd=state_dir, check=False)
    public_remote = git("remote", "get-url", "origin", cwd=ROOT, check=False)
    if state_remote and public_remote and _repo_slug(state_remote) == _repo_slug(public_remote):
        raise SystemExit("Refusing: the state repo is this workspace's own (public) remote.")
    if shutil.which("gh") and state_remote:
        res = subprocess.run(["gh", "repo", "view", _repo_slug(state_remote), "--json", "visibility", "-q", ".visibility"],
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


def ensure_clone(repo: str, state_dir: Path) -> None:
    if not (state_dir / ".git").exists():
        if not repo:
            raise SystemExit("No state repo configured. Set PRO_NETWORK_STATE_REPO or state.repo in preferences.yaml.")
        state_dir.parent.mkdir(parents=True, exist_ok=True)
        git("clone", "--quiet", repo, str(state_dir), cwd=state_dir.parent)
    elif git("remote", cwd=state_dir):
        git("pull", "--quiet", "--ff-only", cwd=state_dir)


def cmd_pull(repo: str, state_dir: Path) -> None:
    ensure_clone(repo, state_dir)
    copied = copy_all(state_dir, ROOT)
    ensure_ignored(copied)
    print(f"pull: {len(copied)} file(s) restored from {state_dir}")
    for c in copied:
        print(f"  {c}")
    try:
        print(secrets_pull(state_dir))
    except vault.VaultError as e:  # the run can go on: posts fall back to copy-ready text
        print(f"secrets: not restored ({e})")


def cmd_push(state_dir: Path) -> None:
    if not (state_dir / ".git").exists():
        raise SystemExit(f"No state repo at {state_dir}. Run `pull` first.")
    safety_check(state_dir)
    copied = copy_all(ROOT, state_dir)
    try:
        note = secrets_stage(state_dir)
    except vault.VaultError as e:
        note = f"secrets: not saved ({e})"
    print(note)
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


# --------------------------------------------------------------------------- LinkedIn session
def _vault_key() -> bytes | None:
    found = vault.load_key()
    return vault.parse_key(found[0]) if found else None


NO_KEY = "secrets: no vault key on this device, so the LinkedIn session was not {} " \
         "(run `state_sync.py secrets import-key --paste`, or set PRO_NETWORK_SECRETS_KEY)"


def secrets_pull(state_dir: Path) -> str:
    """Decrypt the shared session into .env when it is newer than this device's."""
    bundle_path = state_dir / vault.BUNDLE_REL
    if not bundle_path.is_file():
        return "secrets: no shared LinkedIn session yet (sign in once with `/pro-network-skill:setup` or `linkedin.py login`)"
    key = _vault_key()
    if key is None:
        return NO_KEY.format("restored")
    env_file = ROOT / ".env"
    local = vault.session_values(vault.read_env_file(env_file))
    merged = vault.merge(local, vault.read_bundle(bundle_path, key), replace_app=False)
    if merged == local:
        return f"secrets: LinkedIn session up to date ({_days(merged)})"
    ensure_ignored([".env"])
    vault.write_env_file(env_file, merged)
    return f"secrets: LinkedIn session restored into .env ({_days(merged)})"


def secrets_stage(state_dir: Path) -> str:
    """Write this device's session into the state repo, encrypted, if it adds anything."""
    local = vault.session_values(vault.read_env_file(ROOT / ".env"))
    if not local:
        return "secrets: no LinkedIn session in .env to save"
    key = _vault_key()
    if key is None:
        return NO_KEY.format("saved")
    bundle_path = state_dir / vault.BUNDLE_REL
    shared = vault.read_bundle(bundle_path, key)  # raises on a wrong key: never overwrite it
    merged = vault.merge(shared, local, replace_app=True)
    if merged == shared:
        newer = " (the shared one is newer: run `pull`)" if vault.expiry(shared) > vault.expiry(local) else ""
        return f"secrets: shared LinkedIn session already up to date{newer}"
    vault.write_bundle(bundle_path, key, merged)
    return f"secrets: LinkedIn session saved, encrypted ({_days(merged)})"


def _days(values: dict) -> str:
    d = vault.days_left(values)
    return "no token" if d is None else f"token {d} days left"


def _commit_and_push(state_dir: Path, message: str) -> None:
    git("add", "-A", cwd=state_dir)
    if git("status", "--porcelain", cwd=state_dir):
        git("commit", "--quiet", "-m", message, cwd=state_dir)
        if git("remote", cwd=state_dir):
            git("push", "--quiet", cwd=state_dir)


def cmd_secrets(sub: str, flags: set[str], repo: str, state_dir: Path) -> int:
    if sub == "init":
        if repo:
            ensure_clone(repo, state_dir)  # so an existing shared session is seen
        old = vault.load_key()
        if old and "--force" not in flags:
            raise SystemExit(f"A vault key already exists ({old[1]}). On a new device use `secrets import-key`; "
                             "to replace a leaked key use `secrets init --force`.")
        if not old and (state_dir / vault.BUNDLE_REL).is_file():
            raise SystemExit("The state repo already holds a shared session, so a key exists on another device: "
                             "copy it with `secrets show-key --copy` there and run `secrets import-key --paste` here. "
                             f"If that key is lost, delete {vault.BUNDLE_REL} from the state repo and run init again.")
        carried: dict = {}
        if old and (state_dir / vault.BUNDLE_REL).is_file():
            carried = vault.read_bundle(state_dir / vault.BUNDLE_REL, vault.parse_key(old[0]))
            (state_dir / vault.BUNDLE_REL).unlink()
        where = vault.store_key(vault.new_key())
        print(f"vault key created and stored in {where}")
        if carried:
            vault.write_env_file(ROOT / ".env", vault.merge(vault.read_env_file(ROOT / ".env"), carried, False))
        if repo or (state_dir / ".git").exists():
            return cmd_secrets("push", set(), repo, state_dir)
        print("Set state.repo in preferences.yaml, then run `state_sync.py secrets push`.")
        return 0
    if sub == "show-key":
        found = vault.load_key()
        if not found:
            raise SystemExit("No vault key on this device. Run `secrets init` (first device) or `secrets import-key`.")
        if "--copy" in flags:
            if not shutil.which("pbcopy"):
                raise SystemExit("pbcopy not found: run `secrets show-key` in your own terminal instead.")
            subprocess.run(["pbcopy"], input=found[0], text=True, check=True)
            print("vault key copied to the clipboard (paste it into the other device or cloud secret, then clear it)")
            return 0
        if not sys.stdout.isatty():
            raise SystemExit("Refusing to print the vault key where it could be logged. Use `--copy`, "
                             "or run this in your own terminal.")
        print(found[0])
        return 0
    if sub == "import-key":
        if "--paste" in flags:
            if not shutil.which("pbpaste"):
                raise SystemExit("pbpaste not found: pipe the key on stdin instead.")
            text = subprocess.run(["pbpaste"], capture_output=True, text=True, check=True).stdout
        elif sys.stdin.isatty():
            import getpass
            text = getpass.getpass("Vault key (pns1.…): ")
        else:
            text = sys.stdin.readline()
        print(f"vault key stored in {vault.store_key(text.strip())}")
        if repo or (state_dir / ".git").exists():
            return cmd_secrets("pull", set(), repo, state_dir)
        return 0
    if sub == "pull":
        ensure_clone(repo, state_dir)
        msg = secrets_pull(state_dir)
        print(msg)
        return 1 if "no vault key" in msg else 0
    if sub == "push":
        ensure_clone(repo, state_dir)
        safety_check(state_dir)
        msg = secrets_stage(state_dir)
        _commit_and_push(state_dir, "state: update LinkedIn session (encrypted)")
        print(msg)
        return 1 if "no vault key" in msg else 0
    if sub == "status":
        found = vault.load_key()
        local = vault.session_values(vault.read_env_file(ROOT / ".env"))
        print(f"vault key: {found[1] if found else 'none on this device'}")
        print(f"this device (.env): {_days(local) if local else 'no session'}"
              f"{'' if 'LINKEDIN_CLIENT_ID' in local else ', no app credentials'}")
        bundle_path = state_dir / vault.BUNDLE_REL
        if not bundle_path.is_file():
            print("shared session: none in the state repo")
        elif found:
            try:
                print(f"shared session: {_days(vault.read_bundle(bundle_path, vault.parse_key(found[0])))}")
            except vault.VaultError as e:
                print(f"shared session: unreadable ({e})")
        else:
            print("shared session: present (no key to read it)")
        return 0
    print(__doc__)
    return 2


def main(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[0] == "secrets":
        repo, state_dir = read_state_settings()
        try:
            return cmd_secrets(argv[1], set(argv[2:]), repo, state_dir)
        except vault.VaultError as e:
            raise SystemExit(f"secrets: {e}")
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
