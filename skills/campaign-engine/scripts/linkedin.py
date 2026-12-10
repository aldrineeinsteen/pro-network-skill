#!/usr/bin/env python3
"""Publish owner-approved posts with LinkedIn's official API (self-serve products only).

Products on the owner's own LinkedIn developer app:
  * Sign In with LinkedIn using OpenID Connect  → scopes: openid profile
  * Share on LinkedIn                           → scope:  w_member_social

Nothing here reads feeds, comments, analytics or connections. LinkedIn restricts
those for individual members, so the skills use the owner's exports and
pasted text for them.

Commands (run from the workspace root):
  login [--expect NAME|URL]  sign in with no client ID or secret: opens LinkedIn's Token Generator,
                             picks up the token when you click "Copy token", checks it is you,
                             saves it to .env and shares it (encrypted) with your other devices
  auth                       alternative sign-in with LINKEDIN_CLIENT_ID/SECRET in .env
  whoami                     show the signed-in member and the token's remaining days
  token-status               days until the 60-day token expires (exit 1 if < 7)
  approve FILE --at "YYYY-MM-DD HH:MM" --owner-approved [--slot dayNN]
                             freeze the approved text in the publish queue
  publish-due [--dry-run]    publish queued posts whose time has come (within limits)
  post FILE --owner-approved [--dry-run]
                             approve and publish now
  mark-posted ID [--url URL] record a post the owner published by hand
  cancel ID                  withdraw a queued post
  list                       show the queue

With no token, publish-due prints the copy-ready text instead of posting, and
the owner posts it by hand and then runs mark-posted.

Shared session (sign in once, use everywhere): when a private state repo and a
vault key are set up (scripts/state_sync.py, `secrets`), `login`/`auth` save the new
session to the state repo encrypted, and every command that needs the token first
pulls the shared session if this device has none or its token is within 7 days of
expiry. Without that setup, each device keeps its own .env as before.

Settings come from the environment or .env: LINKEDIN_CLIENT_ID, LINKEDIN_CLIENT_SECRET,
LINKEDIN_ACCESS_TOKEN, LINKEDIN_TOKEN_EXPIRES_AT, LINKEDIN_PERSON_URN, plus
LINKEDIN_API_VERSION (default from preferences.yaml, else 202611).
Standard library only (Python 3.9+).
"""
from __future__ import annotations

import argparse
import hashlib
import http.server
import json
import os
import re
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

AUTH_URL = "https://www.linkedin.com/oauth/v2/authorization"
TOKEN_URL = "https://www.linkedin.com/oauth/v2/accessToken"
USERINFO_URL = "https://api.linkedin.com/v2/userinfo"
POSTS_URL = "https://api.linkedin.com/rest/posts"
UGC_URL = "https://api.linkedin.com/v2/ugcPosts"
SCOPES = "openid profile w_member_social"
DEFAULT_API_VERSION = "202611"
REDIRECT_PORT = 8765
RENEW_DAYS = 7
TOKEN_GENERATOR_URL = "https://www.linkedin.com/developers/tools/oauth/token-generator"
TOKEN_LIFETIME_DAYS = 60          # LinkedIn's documented lifetime for member access tokens
TOKEN_SHAPE = re.compile(r"^[A-Za-z0-9._~+/=-]{100,}$")  # a single long opaque string, no spaces

ROOT = Path(os.environ.get("PRO_NETWORK_ROOT", Path.cwd()))
ENV_FILE = ROOT / ".env"
QUEUE = ROOT / "data" / "linkedin-posts.jsonl"
PREFS = ROOT / "config" / "preferences.yaml"
PUBLISHED = {"published", "manual-published"}
# The state-sync script that carries the encrypted session between devices (repo or plugin root).
STATE_SYNC = Path(__file__).resolve().parents[3] / "scripts" / "state_sync.py"
TOKEN_KEYS = ("LINKEDIN_ACCESS_TOKEN", "LINKEDIN_TOKEN_EXPIRES_AT", "LINKEDIN_PERSON_URN")


# --------------------------------------------------------------------------- settings
def load_env() -> dict[str, str]:
    values: dict[str, str] = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            m = re.match(r"\s*([A-Z0-9_]+)\s*=\s*(.*)\s*$", line)
            if m and not line.lstrip().startswith("#"):
                values[m.group(1)] = m.group(2).strip().strip('"').strip("'")
    environ = {k: v for k, v in os.environ.items() if k.startswith("LINKEDIN_")}
    if _expiry(values) > _expiry(environ):
        # .env holds a newer session (e.g. pulled from the state repo): an older
        # token left in the environment's secrets must not shadow it.
        environ = {k: v for k, v in environ.items() if k not in TOKEN_KEYS}
    values.update(environ)
    return values


def _expiry(values: dict[str, str]) -> float:
    if not values.get("LINKEDIN_ACCESS_TOKEN"):
        return 0.0
    try:
        return float(values.get("LINKEDIN_TOKEN_EXPIRES_AT") or 0)
    except ValueError:
        return 0.0


def save_env(updates: dict[str, str]) -> None:
    lines = ENV_FILE.read_text(encoding="utf-8").splitlines() if ENV_FILE.exists() else []
    keys = set(updates)
    lines = [ln for ln in lines if ln.split("=", 1)[0].strip() not in keys]
    lines += [f"{k}={v}" for k, v in updates.items()]
    ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.chmod(ENV_FILE, 0o600)


def pref(path: str, default: str) -> str:
    """Read a scalar like 'posting.max_per_day' from preferences.yaml (flat, 2 levels)."""
    if not PREFS.exists():
        return default
    text = PREFS.read_text(encoding="utf-8")
    parts = path.split(".")
    if len(parts) == 1:
        m = re.search(rf"^{parts[0]}:\s*\"?([^\"#\n]+?)\"?\s*(?:#.*)?$", text, re.MULTILINE)
        return m.group(1).strip() if m else default
    block = re.search(rf"^{parts[0]}:\n((?:[ \t]+.*\n?)*)", text, re.MULTILINE)
    if not block:
        return default
    m = re.search(rf"^[ \t]+{parts[1]}:\s*\"?([^\"#\n]+?)\"?\s*(?:#.*)?$", block.group(1), re.MULTILINE)
    return m.group(1).strip() if m else default


def tz() -> ZoneInfo:
    return ZoneInfo(pref("timezone", "Europe/London"))


def now() -> datetime:
    override = os.environ.get("PRO_NETWORK_NOW")  # for tests and dry runs
    return datetime.fromisoformat(override).astimezone(tz()) if override else datetime.now(tz())


# --------------------------------------------------------------------------- text
RESERVED = re.compile(r"([\\|{}@\[\]()<>#*_~])")
HASHTAG = re.compile(r"(?<![\w#])#(\w+)")


def clean_draft(text: str) -> str:
    """Strip claim-id comments and surrounding blank lines from a final draft file."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    text = re.sub(r"[ \t]+\n", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def to_little_text(text: str) -> str:
    """Escape LinkedIn 'little text' reserved characters and turn #tags into hashtag templates."""
    out, last = [], 0
    for m in HASHTAG.finditer(text):
        out.append(RESERVED.sub(r"\\\1", text[last:m.start()]))
        out.append("{hashtag|\\#|" + m.group(1) + "}")
        last = m.end()
    out.append(RESERVED.sub(r"\\\1", text[last:]))
    return "".join(out)


# --------------------------------------------------------------------------- queue
def read_queue() -> list[dict]:
    if not QUEUE.exists():
        return []
    return [json.loads(ln) for ln in QUEUE.read_text(encoding="utf-8").splitlines() if ln.strip()]


def write_queue(items: list[dict]) -> None:
    QUEUE.parent.mkdir(parents=True, exist_ok=True)
    QUEUE.write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items), encoding="utf-8")


def find(items: list[dict], item_id: str) -> dict:
    for i in items:
        if i["id"] == item_id:
            return i
    raise SystemExit(f"No queued post with id {item_id!r}. Run `list`.")


def published_counts(items: list[dict], at: datetime) -> tuple[int, int]:
    day, week_start = at.date(), (at - timedelta(days=at.weekday())).date()
    today = week = 0
    for i in items:
        if i["status"] in PUBLISHED and i.get("published_at"):
            d = datetime.fromisoformat(i["published_at"]).astimezone(tz()).date()
            today += d == day
            week += week_start <= d <= day
    return today, week


def limits() -> tuple[int, int]:
    return int(pref("posting.max_per_day", "1")), int(pref("posting.max_per_week", "5"))


# --------------------------------------------------------------------------- http
def _send(req: urllib.request.Request) -> tuple[int, dict, bytes]:
    """Single network seam; tests replace it."""
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, {k.lower(): v for k, v in resp.headers.items()}, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read()


def api_error(status: int, body: bytes) -> str:
    hint = {401: "token expired or revoked: run `login` again",
            403: "the app lacks permission for this call",
            426: "LINKEDIN_API_VERSION is no longer active: set a newer YYYYMM in preferences.yaml (linkedin.api_version)",
            429: "LinkedIn rate limit reached (150 member calls/day): try tomorrow"}.get(status, "")
    return f"LinkedIn API {status}: {body[:300].decode('utf-8', 'replace')}" + (f" ({hint})" if hint else "")


def userinfo_status(token: str) -> tuple[int, dict, bytes]:
    status, _, body = _send(urllib.request.Request(USERINFO_URL, headers={"Authorization": f"Bearer {token}"}))
    return status, (json.loads(body) if status == 200 else {}), body


def userinfo(token: str) -> dict:
    status, me, body = userinfo_status(token)
    if status != 200:
        raise SystemExit(api_error(status, body))
    return me


def create_post(text: str, env: dict[str, str]) -> str:
    """Create a public text post; returns the post URN. Falls back to ugcPosts if /rest/posts is refused."""
    token, author = env["LINKEDIN_ACCESS_TOKEN"], env["LINKEDIN_PERSON_URN"]
    version = env.get("LINKEDIN_API_VERSION") or pref("linkedin.api_version", DEFAULT_API_VERSION)
    body = {
        "author": author,
        "commentary": to_little_text(text),
        "visibility": "PUBLIC",
        "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [], "thirdPartyDistributionChannels": []},
        "lifecycleState": "PUBLISHED",
        "isReshareDisabledByAuthor": False,
    }
    req = urllib.request.Request(POSTS_URL, data=json.dumps(body).encode(), method="POST", headers={
        "Authorization": f"Bearer {token}", "Content-Type": "application/json",
        "X-Restli-Protocol-Version": "2.0.0", "LinkedIn-Version": version})
    status, headers, resp = _send(req)
    if status == 201:
        return headers.get("x-restli-id", "")
    if status != 403:
        raise SystemExit(api_error(status, resp))

    legacy = {
        "author": author,
        "lifecycleState": "PUBLISHED",
        "specificContent": {"com.linkedin.ugc.ShareContent": {
            "shareCommentary": {"text": text}, "shareMediaCategory": "NONE"}},
        "visibility": {"com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"},
    }
    req = urllib.request.Request(UGC_URL, data=json.dumps(legacy).encode(), method="POST", headers={
        "Authorization": f"Bearer {token}", "Content-Type": "application/json",
        "X-Restli-Protocol-Version": "2.0.0"})
    status, headers, resp = _send(req)
    if status == 201:
        return headers.get("x-restli-id", "")
    raise SystemExit(api_error(status, resp))


def token_days_left(env: dict[str, str]) -> float | None:
    exp = env.get("LINKEDIN_TOKEN_EXPIRES_AT")
    return (float(exp) - time.time()) / 86400 if exp else None


def have_token(env: dict[str, str]) -> bool:
    days = token_days_left(env)
    return bool(env.get("LINKEDIN_ACCESS_TOKEN") and env.get("LINKEDIN_PERSON_URN")) and (days is None or days > 0)


# --------------------------------------------------------------------------- shared session
def sync_session(direction: str) -> None:
    """Run `state_sync.py secrets pull|push`. Silent when no state repo is set up."""
    if not STATE_SYNC.is_file():
        return
    import subprocess
    res = subprocess.run([sys.executable, str(STATE_SYNC), "secrets", direction], capture_output=True, text=True,
                         env={**os.environ, "PRO_NETWORK_ROOT": str(ROOT)})
    out = (res.stdout + res.stderr).strip()
    if "No state repo configured" in out:
        return
    for line in out.splitlines():
        print(line if line.startswith("secrets") else f"secrets: {line}", file=sys.stderr)


def ensure_session(need_app: bool = False) -> dict[str, str]:
    """Load settings, first pulling the shared session when this device lacks a usable one."""
    env = load_env()
    days = token_days_left(env)
    stale = not have_token(env) or (days is not None and days < RENEW_DAYS)
    if stale or (need_app and not (env.get("LINKEDIN_CLIENT_ID") and env.get("LINKEDIN_CLIENT_SECRET"))):
        sync_session("pull")
        env = load_env()
    return env


# --------------------------------------------------------------------------- commands
def cmd_auth(args) -> None:
    env = ensure_session(need_app=True)
    cid, secret = env.get("LINKEDIN_CLIENT_ID"), env.get("LINKEDIN_CLIENT_SECRET")
    if not cid or not secret:
        raise SystemExit("Set LINKEDIN_CLIENT_ID and LINKEDIN_CLIENT_SECRET in .env (from your app at "
                         "https://www.linkedin.com/developers/apps → Auth).")
    redirect = f"http://localhost:{args.port}/callback"
    state = secrets.token_urlsafe(16)
    url = AUTH_URL + "?" + urllib.parse.urlencode({
        "response_type": "code", "client_id": cid, "redirect_uri": redirect, "scope": SCOPES, "state": state})
    result: dict[str, str] = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            result.update({k: v[0] for k, v in q.items()})
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"LinkedIn sign-in received. You can close this tab.")

        def log_message(self, *a):
            pass

    print(f"Add this redirect URL to your app if you haven't: {redirect}\nOpening: {url}")
    webbrowser.open(url)
    with http.server.HTTPServer(("127.0.0.1", args.port), Handler) as srv:
        srv.timeout = 300
        srv.handle_request()
    if result.get("state") != state or "code" not in result:
        raise SystemExit(f"Sign-in failed: {result.get('error_description') or result.get('error') or 'state mismatch'}")

    data = urllib.parse.urlencode({"grant_type": "authorization_code", "code": result["code"],
                                   "client_id": cid, "client_secret": secret, "redirect_uri": redirect}).encode()
    status, _, body = _send(urllib.request.Request(TOKEN_URL, data=data, method="POST", headers={
        "Content-Type": "application/x-www-form-urlencoded"}))
    if status != 200:
        raise SystemExit(api_error(status, body))
    tok = json.loads(body)
    me = userinfo(tok["access_token"])
    save_env({"LINKEDIN_ACCESS_TOKEN": tok["access_token"],
              "LINKEDIN_TOKEN_EXPIRES_AT": str(int(time.time() + int(tok.get("expires_in", 0)))),
              "LINKEDIN_PERSON_URN": f"urn:li:person:{me['sub']}"})
    print(f"Signed in as {me.get('name')}. Token saved to .env, valid {int(tok.get('expires_in', 0)) // 86400} days.")
    sync_session("push")  # share it with the owner's other devices and cloud runs


# --------------------------------------------------------------------------- login (no client secret)
def _letters(text: str) -> str:
    return re.sub(r"[^a-z]", "", text.lower())


def identity_check(expect: str, me: dict) -> tuple[bool, str]:
    """Does the signed-in member match the name or profile URL the owner gave?
    A name must match; a URL can only be compared loosely (vanity slugs vary)."""
    name = me.get("name") or " ".join(filter(None, [me.get("given_name"), me.get("family_name")]))
    if not expect:
        return True, f"signed in as {name}"
    m = re.search(r"linkedin\.com/in/([^/?#]+)", expect)
    if m:
        slug = _letters(urllib.parse.unquote(m.group(1)))
        parts = [_letters(w) for w in name.split() if _letters(w)]
        if parts and all(p in slug for p in parts):
            return True, f"signed in as {name}, matches {expect}"
        return True, (f"signed in as {name}; couldn't match it to {expect} automatically "
                      "(vanity URLs vary), so check the name is yours")
    want = [_letters(w) for w in expect.split() if _letters(w)]
    have = {_letters(w) for w in name.split()}
    if want and all(w in have for w in want):
        return True, f"signed in as {name}"
    return False, f"the token belongs to {name!r}, not {expect!r}"


def read_clipboard() -> str | None:
    import shutil
    import subprocess
    if not shutil.which("pbpaste"):
        return None
    return subprocess.run(["pbpaste"], capture_output=True, text=True).stdout


def clear_clipboard(token: str) -> None:
    import shutil
    import subprocess
    if shutil.which("pbcopy") and (read_clipboard() or "").strip() == token:
        subprocess.run(["pbcopy"], input="", text=True)


def wait_for_token(timeout: float, interval: float = 1.0) -> tuple[str, dict]:
    """Watch the clipboard for a new token that LinkedIn accepts; return it with the member's info."""
    first = read_clipboard()
    if first is None:
        raise SystemExit("No clipboard access (pbpaste). Pipe the token in instead: `linkedin.py login --stdin`.")
    seen = {first.strip()}
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        cur = (read_clipboard() or "").strip()
        if cur not in seen:
            seen.add(cur)
            if TOKEN_SHAPE.match(cur):
                status, me, body = userinfo_status(cur)
                if status == 200:
                    return cur, me
                print(f"copied text isn't a usable token ({api_error(status, body)}); still waiting…")
        time.sleep(interval)
    raise SystemExit(f"No token copied within {int(timeout)} s. Run `login` again when ready.")


def cmd_login(args) -> int:
    if args.stdin:
        token = sys.stdin.readline().strip()
        status, me, body = userinfo_status(token)
        if status != 200:
            raise SystemExit(api_error(status, body))
    else:
        print("1. On the page that opens, sign in to LinkedIn if asked, then:\n"
              "   pick your app → tick openid, profile, w_member_social → Request access token → Allow\n"
              "2. Click \"Copy token\". That's all: this script picks it up from the clipboard.\n"
              f"Opening {TOKEN_GENERATOR_URL}", flush=True)
        if not args.no_browser:
            webbrowser.open(TOKEN_GENERATOR_URL)
        token, me = wait_for_token(args.timeout)
        clear_clipboard(token)
    ok, msg = identity_check(args.expect or "", me)
    if not ok:
        raise SystemExit(f"Not saved: {msg}. Sign in to LinkedIn as yourself and run `login` again.")
    days = args.days
    save_env({"LINKEDIN_ACCESS_TOKEN": token,
              "LINKEDIN_TOKEN_EXPIRES_AT": str(int(time.time() + days * 86400)),
              "LINKEDIN_PERSON_URN": f"urn:li:person:{me['sub']}"})
    print(f"{msg}. Token saved to .env (assumed valid {days} days; renew with `login` when warned).")
    sync_session("push")
    return 0


def cmd_whoami(_args) -> None:
    env = ensure_session()
    if not env.get("LINKEDIN_ACCESS_TOKEN"):
        raise SystemExit("No LinkedIn token. Run `login` once on any device; other devices and cloud runs "
                         "then pull it (state_sync.py secrets).")
    me = userinfo(env["LINKEDIN_ACCESS_TOKEN"])
    days = token_days_left(env)
    print(json.dumps({"name": me.get("name"), "person_urn": f"urn:li:person:{me.get('sub')}",
                      "token_days_left": round(days, 1) if days is not None else "unknown"}, indent=2))


def cmd_token_status(_args) -> int:
    env = ensure_session()
    days = token_days_left(env)
    if not env.get("LINKEDIN_ACCESS_TOKEN"):
        print("no token: posts will be handed over as copy-ready text")
        return 1
    if days is None:
        print("token present, expiry unknown")
        return 0
    print(f"token expires in {days:.1f} days" + ("  ← run `login` again soon" if days < RENEW_DAYS else ""))
    return 1 if days < RENEW_DAYS else 0


def cmd_approve(args, publish_at: datetime | None = None) -> dict:
    if not args.owner_approved:
        raise SystemExit("Refusing: pass --owner-approved only after the owner said yes to this exact text.")
    text = clean_draft(Path(args.file).read_text(encoding="utf-8"))
    if not text:
        raise SystemExit("Draft is empty.")
    if len(text) > 3000:
        raise SystemExit(f"Post is {len(text)} characters; LinkedIn allows 3,000.")
    at = publish_at or datetime.strptime(args.at, "%Y-%m-%d %H:%M").replace(tzinfo=tz())
    items = read_queue()
    slot = args.slot or Path(args.file).stem
    item_id = f"{slot}-{at:%Y%m%d%H%M}"
    if any(i["id"] == item_id for i in items):
        raise SystemExit(f"{item_id} is already queued.")
    item = {"id": item_id, "slot": slot, "source": str(args.file), "text": text,
            "sha256": hashlib.sha256(text.encode()).hexdigest(), "approved_at": now().isoformat(),
            "publish_at": at.isoformat(), "status": "approved", "post_urn": None, "published_at": None}
    items.append(item)
    write_queue(items)
    print(f"queued {item_id} for {at:%a %d %b %Y %H:%M %Z}")
    return item


def cmd_publish_due(args, only: str | None = None) -> int:
    env, items, t = ensure_session(), read_queue(), now()
    per_day, per_week = limits()
    due = sorted((i for i in items if i["status"] == "approved" and datetime.fromisoformat(i["publish_at"]) <= t
                  and (only is None or i["id"] == only)),
                 key=lambda i: i["publish_at"])
    if not due:
        print("nothing due")
        return 0
    rc = 0
    for item in due:
        if hashlib.sha256(item["text"].encode()).hexdigest() != item["sha256"]:
            print(f"SKIP {item['id']}: text changed after approval; ask the owner again")
            rc = 1
            continue
        today, week = published_counts(items, t)
        if today >= per_day or week >= per_week:
            print(f"HOLD {item['id']}: limit reached ({today}/{per_day} today, {week}/{per_week} this week)")
            rc = 1
            continue
        if args.dry_run:
            print(f"DRY RUN {item['id']}: would publish {len(item['text'])} chars as "
                  f"{env.get('LINKEDIN_PERSON_URN', '(no token: manual)')}\n---\n{to_little_text(item['text'])}\n---")
            continue
        if not have_token(env):
            print(f"MANUAL {item['id']}: no valid token. Post this text yourself, then run "
                  f"`mark-posted {item['id']} --url <post url>`:\n---\n{item['text']}\n---")
            rc = 1
            continue
        urn = create_post(item["text"], env)
        item.update(status="published", post_urn=urn, published_at=now().isoformat())
        write_queue(items)
        print(f"PUBLISHED {item['id']} → {urn}")
    return rc


def cmd_post(args) -> int:
    item = cmd_approve(args, publish_at=now())
    rc = cmd_publish_due(args, only=item["id"])
    if args.dry_run:  # don't leave a dry-run item queued
        write_queue([i for i in read_queue() if i["id"] != item["id"]])
    return rc


def cmd_mark_posted(args) -> None:
    items = read_queue()
    item = find(items, args.id)
    item.update(status="manual-published", post_urn=args.url, published_at=now().isoformat())
    write_queue(items)
    print(f"recorded {args.id} as posted by hand")


def cmd_cancel(args) -> None:
    items = read_queue()
    item = find(items, args.id)
    if item["status"] in PUBLISHED:
        raise SystemExit("Already published; delete it on LinkedIn if needed.")
    item["status"] = "cancelled"
    write_queue(items)
    print(f"cancelled {args.id}")


def cmd_list(_args) -> None:
    items = read_queue()
    if not items:
        print("queue empty")
    for i in items:
        print(f"{i['id']:<28} {i['status']:<17} {i['publish_at'][:16]}  {i['text'][:60]!r}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    lg = sub.add_parser("login")
    lg.add_argument("--expect", help="your LinkedIn name or profile URL, to check the token is yours")
    lg.add_argument("--timeout", type=float, default=300, help="seconds to wait for the copied token")
    lg.add_argument("--days", type=int, default=TOKEN_LIFETIME_DAYS, help="token lifetime to record")
    lg.add_argument("--stdin", action="store_true", help="read the token from stdin instead of the clipboard")
    lg.add_argument("--no-browser", action="store_true")
    a = sub.add_parser("auth")
    a.add_argument("--port", type=int, default=REDIRECT_PORT)
    sub.add_parser("whoami")
    sub.add_parser("token-status")
    for name in ("approve", "post"):
        s = sub.add_parser(name)
        s.add_argument("file")
        s.add_argument("--owner-approved", action="store_true")
        s.add_argument("--slot")
        if name == "approve":
            s.add_argument("--at", required=True, help='"YYYY-MM-DD HH:MM" in preferences timezone')
        else:
            s.add_argument("--dry-run", action="store_true")
    d = sub.add_parser("publish-due")
    d.add_argument("--dry-run", action="store_true")
    m = sub.add_parser("mark-posted")
    m.add_argument("id")
    m.add_argument("--url")
    c = sub.add_parser("cancel")
    c.add_argument("id")
    sub.add_parser("list")
    args = p.parse_args(argv)
    handlers = {"login": cmd_login, "auth": cmd_auth, "whoami": cmd_whoami, "token-status": cmd_token_status, "approve": cmd_approve,
                "post": cmd_post, "publish-due": cmd_publish_due, "mark-posted": cmd_mark_posted,
                "cancel": cmd_cancel, "list": cmd_list}
    rc = handlers[args.cmd](args)
    return rc if isinstance(rc, int) else 0


if __name__ == "__main__":
    sys.exit(main())
