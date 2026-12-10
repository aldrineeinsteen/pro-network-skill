"""Tests for skills/campaign-engine/scripts/linkedin.py. No network: the HTTP seam is faked."""
import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "skills" / "campaign-engine" / "scripts" / "linkedin.py"

spec = importlib.util.spec_from_file_location("linkedin_client", SCRIPT)
li = importlib.util.module_from_spec(spec)
sys.modules["linkedin_client"] = li
spec.loader.exec_module(li)

PREFS = """timezone: Europe/London
posting:
  days: [Mon, Tue, Wed, Thu, Fri]
  time: "08:15"
  max_per_day: 1
  max_per_week: 5
linkedin:
  api_version: "202611"        # comment
"""


GOOD_TOKEN = "AQ" + "x1_-" * 40


class FakeLinkedIn:
    def __init__(self, posts_status=201):
        self.calls = []
        self.posts_status = posts_status

    def __call__(self, req):
        body = json.loads(req.data) if req.data else None
        self.calls.append((req.full_url, {k.lower(): v for k, v in req.header_items()}, body))
        if req.full_url == li.POSTS_URL:
            if self.posts_status == 201:
                return 201, {"x-restli-id": f"urn:li:share:{len(self.calls)}"}, b""
            return self.posts_status, {}, b'{"message":"denied"}'
        if req.full_url == li.UGC_URL:
            return 201, {"x-restli-id": "urn:li:ugcPost:99"}, b""
        if req.full_url == li.USERINFO_URL:
            if req.get_header("Authorization") == f"Bearer {GOOD_TOKEN}":
                return 200, {}, json.dumps({"sub": "abc123", "name": "Fictional Person"}).encode()
            return 401, {}, b'{"message":"invalid token"}'
        return 404, {}, b""


class LinkedInClientTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / "config").mkdir()
        (root / "config" / "preferences.yaml").write_text(PREFS)
        self.draft = root / "day01-final.md"
        self.draft.write_text("Most pilots stall around the model, not in it. <!-- C1 -->\n\nWhat stalled yours?\n\n#AgenticAI #ModelRisk\n")
        self._saved = {k: getattr(li, k) for k in ("ROOT", "ENV_FILE", "QUEUE", "PREFS", "_send", "STATE_SYNC")}
        li.STATE_SYNC = root / "no-state-sync.py"   # no shared session in unit tests
        li.ROOT, li.ENV_FILE = root, root / ".env"
        li.QUEUE, li.PREFS = root / "data" / "linkedin-posts.jsonl", root / "config" / "preferences.yaml"
        self._env = {k: os.environ.pop(k) for k in list(os.environ) if k.startswith("LINKEDIN_") or k == "PRO_NETWORK_NOW"}
        os.environ["PRO_NETWORK_NOW"] = "2027-01-04T08:20:00+00:00"   # Monday
        self.fake = FakeLinkedIn()
        li._send = self.fake

    def tearDown(self):
        for k, v in self._saved.items():
            setattr(li, k, v)
        for k in [k for k in os.environ if k.startswith("LINKEDIN_") or k == "PRO_NETWORK_NOW"]:
            del os.environ[k]
        os.environ.update(self._env)
        self.tmp.cleanup()

    def run_cli(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                rc = li.main(list(argv))
            except SystemExit as e:
                return (e.code if isinstance(e.code, int) else 1), out.getvalue() + str(e.code)
        return rc, out.getvalue()

    def with_token(self, days=30):
        os.environ.update({"LINKEDIN_ACCESS_TOKEN": "t0k", "LINKEDIN_PERSON_URN": "urn:li:person:abc",
                           "LINKEDIN_TOKEN_EXPIRES_AT": str(int(time.time() + days * 86400))})

    # ---- text
    def test_little_text_escapes_and_hashtags(self):
        self.assertEqual(li.to_little_text("Cost (per call) @team_a #FinOps"),
                         r"Cost \(per call\) \@team\_a {hashtag|\#|FinOps}")
        self.assertEqual(li.to_little_text("C# and a#b"), r"C\# and a\#b")

    def test_clean_draft_strips_claim_comments(self):
        self.assertNotIn("C1", li.clean_draft(self.draft.read_text()))

    # ---- approval gate
    def test_approve_requires_owner_flag(self):
        rc, out = self.run_cli("approve", str(self.draft), "--at", "2027-01-04 08:15")
        self.assertNotEqual(rc, 0)
        self.assertIn("--owner-approved", out)
        self.assertFalse(li.QUEUE.exists())

    def test_publish_due_without_token_hands_over_text(self):
        self.run_cli("approve", str(self.draft), "--at", "2027-01-04 08:15", "--owner-approved", "--slot", "day01")
        rc, out = self.run_cli("publish-due")
        self.assertEqual(rc, 1)
        self.assertIn("MANUAL day01-202701040815", out)
        self.assertEqual(self.fake.calls, [])
        self.assertEqual(li.read_queue()[0]["status"], "approved")
        self.run_cli("mark-posted", "day01-202701040815", "--url", "https://www.linkedin.com/feed/update/x")
        self.assertEqual(li.read_queue()[0]["status"], "manual-published")

    def test_publish_due_posts_with_headers_and_body(self):
        self.with_token()
        self.run_cli("approve", str(self.draft), "--at", "2027-01-04 08:15", "--owner-approved", "--slot", "day01")
        rc, out = self.run_cli("publish-due")
        self.assertEqual(rc, 0, out)
        url, headers, body = self.fake.calls[0]
        self.assertEqual(url, li.POSTS_URL)
        self.assertEqual(headers["linkedin-version"], "202611")
        self.assertEqual(headers["x-restli-protocol-version"], "2.0.0")
        self.assertEqual(body["author"], "urn:li:person:abc")
        self.assertIn("{hashtag|\\#|AgenticAI}", body["commentary"])
        item = li.read_queue()[0]
        self.assertEqual((item["status"], item["post_urn"]), ("published", "urn:li:share:1"))

    def test_not_due_yet_is_left_alone(self):
        self.with_token()
        self.run_cli("approve", str(self.draft), "--at", "2027-01-05 08:15", "--owner-approved")
        rc, out = self.run_cli("publish-due")
        self.assertIn("nothing due", out)
        self.assertEqual(self.fake.calls, [])

    def test_daily_limit_holds_second_post(self):
        self.with_token()
        other = self.draft.with_name("day02-final.md")
        other.write_text("A second post.")
        self.run_cli("approve", str(self.draft), "--at", "2027-01-04 08:15", "--owner-approved", "--slot", "day01")
        self.run_cli("approve", str(other), "--at", "2027-01-04 08:16", "--owner-approved", "--slot", "day02")
        rc, out = self.run_cli("publish-due")
        self.assertIn("PUBLISHED day01", out)
        self.assertIn("HOLD day02", out)
        self.assertEqual(len(self.fake.calls), 1)

    def test_text_changed_after_approval_is_skipped(self):
        self.with_token()
        self.run_cli("approve", str(self.draft), "--at", "2027-01-04 08:15", "--owner-approved", "--slot", "day01")
        items = li.read_queue()
        items[0]["text"] += " (edited)"
        li.write_queue(items)
        rc, out = self.run_cli("publish-due")
        self.assertIn("SKIP day01", out)
        self.assertEqual(self.fake.calls, [])

    def test_falls_back_to_ugcposts_on_403(self):
        self.with_token()
        self.fake.posts_status = 403
        self.run_cli("approve", str(self.draft), "--at", "2027-01-04 08:15", "--owner-approved", "--slot", "day01")
        rc, out = self.run_cli("publish-due")
        self.assertEqual([c[0] for c in self.fake.calls], [li.POSTS_URL, li.UGC_URL])
        ugc_body = self.fake.calls[1][2]
        self.assertIn("#AgenticAI", ugc_body["specificContent"]["com.linkedin.ugc.ShareContent"]["shareCommentary"]["text"])
        self.assertEqual(li.read_queue()[0]["post_urn"], "urn:li:ugcPost:99")

    def test_expired_token_falls_back_to_manual(self):
        self.with_token(days=-1)
        self.run_cli("approve", str(self.draft), "--at", "2027-01-04 08:15", "--owner-approved", "--slot", "day01")
        rc, out = self.run_cli("publish-due")
        self.assertIn("MANUAL", out)
        self.assertEqual(self.fake.calls, [])

    def test_post_dry_run_sends_nothing_and_leaves_no_queue_entry(self):
        self.with_token()
        rc, out = self.run_cli("post", str(self.draft), "--owner-approved", "--dry-run")
        self.assertIn("DRY RUN", out)
        self.assertEqual(self.fake.calls, [])
        self.assertEqual(li.read_queue(), [])

    def test_post_now_publishes_only_that_item(self):
        self.with_token()
        other = self.draft.with_name("other-final.md")
        other.write_text("Queued for earlier but should not be swept up.")
        self.run_cli("approve", str(other), "--at", "2027-01-04 07:00", "--owner-approved", "--slot", "other")
        os.environ["PRO_NETWORK_NOW"] = "2027-01-05T09:00:00+00:00"
        rc, out = self.run_cli("post", str(self.draft), "--owner-approved", "--slot", "day01")
        self.assertIn("PUBLISHED day01", out)
        self.assertNotIn("other", out)
        statuses = {i["slot"]: i["status"] for i in li.read_queue()}
        self.assertEqual(statuses, {"other": "approved", "day01": "published"})

    def test_sunset_version_error_is_explained(self):
        self.with_token()
        self.fake.posts_status = 426
        self.run_cli("approve", str(self.draft), "--at", "2027-01-04 08:15", "--owner-approved", "--slot", "day01")
        rc, out = self.run_cli("publish-due")
        self.assertNotEqual(rc, 0)
        self.assertIn("api_version", out)

    def test_env_file_is_read_and_private(self):
        li.save_env({"LINKEDIN_ACCESS_TOKEN": "x", "LINKEDIN_PERSON_URN": "urn:li:person:y"})
        self.assertEqual(oct(li.ENV_FILE.stat().st_mode & 0o777), "0o600")
        self.assertEqual(li.load_env()["LINKEDIN_PERSON_URN"], "urn:li:person:y")

    def test_newer_env_file_token_beats_stale_environment_secret(self):
        later = str(int(time.time() + 50 * 86400))
        li.save_env({"LINKEDIN_ACCESS_TOKEN": "fresh", "LINKEDIN_PERSON_URN": "urn:li:person:y",
                     "LINKEDIN_TOKEN_EXPIRES_AT": later})
        self.with_token(days=3)   # an old token still set as a cloud secret
        env = li.load_env()
        self.assertEqual(env["LINKEDIN_ACCESS_TOKEN"], "fresh")
        self.assertEqual(env["LINKEDIN_TOKEN_EXPIRES_AT"], later)

    # ------------------------------------------------------------------ login (no client secret)
    def login(self, *argv, stdin=""):
        saved = sys.stdin
        sys.stdin = io.StringIO(stdin)
        try:
            return self.run_cli("login", *argv)
        finally:
            sys.stdin = saved

    def test_login_saves_token_urn_and_60_day_expiry(self):
        rc, out = self.login("--stdin", "--expect", "Fictional Person", stdin=GOOD_TOKEN + "\n")
        self.assertEqual(rc, 0, out)
        env = li.load_env()
        self.assertEqual(env["LINKEDIN_ACCESS_TOKEN"], GOOD_TOKEN)
        self.assertEqual(env["LINKEDIN_PERSON_URN"], "urn:li:person:abc123")
        self.assertAlmostEqual(li.token_days_left(env), 60, delta=0.1)
        self.assertNotIn(GOOD_TOKEN, out)                       # never echoed
        self.assertNotIn("LINKEDIN_CLIENT_SECRET", env)         # no app secret involved

    def test_login_refuses_someone_elses_token(self):
        rc, out = self.login("--stdin", "--expect", "Another Name", stdin=GOOD_TOKEN + "\n")
        self.assertNotEqual(rc, 0)
        self.assertIn("Not saved", out)
        self.assertFalse(li.ENV_FILE.exists())

    def test_login_rejects_an_invalid_token(self):
        rc, out = self.login("--stdin", stdin="AQ" + "z" * 150 + "\n")
        self.assertNotEqual(rc, 0)
        self.assertIn("401", out)
        self.assertFalse(li.ENV_FILE.exists())

    def test_identity_check_by_name_and_url(self):
        me = {"name": "Fictional Person", "sub": "abc"}
        self.assertTrue(li.identity_check("fictional person", me)[0])
        self.assertTrue(li.identity_check("https://www.linkedin.com/in/fictional-person-12ab/", me)[0])
        ok, msg = li.identity_check("https://www.linkedin.com/in/fp-architect", me)
        self.assertTrue(ok)                                     # vanity slugs vary: warn, don't block
        self.assertIn("check the name", msg)
        self.assertFalse(li.identity_check("Someone Else", me)[0])

    def test_wait_for_token_ignores_old_clipboard_and_junk(self):
        clips = iter([GOOD_TOKEN, GOOD_TOKEN, "hello world", "AQ" + "q" * 120, GOOD_TOKEN + " "])
        state = {"cur": GOOD_TOKEN}

        def fake_clip():
            state["cur"] = next(clips, state["cur"])
            return state["cur"]
        saved = li.read_clipboard, li.time.sleep
        li.read_clipboard, li.time.sleep = fake_clip, lambda _s: None
        try:
            # The token already on the clipboard before login started must not be taken.
            with self.assertRaises(SystemExit), contextlib.redirect_stdout(io.StringIO()):
                li.wait_for_token(timeout=0.05)
            clips = iter(["old clipboard", "hello world", "AQ" + "q" * 120, GOOD_TOKEN])
            state["cur"] = None
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                token, me = li.wait_for_token(timeout=5)
            self.assertEqual(token, GOOD_TOKEN)
            self.assertEqual(me["sub"], "abc123")
            self.assertIn("still waiting", out.getvalue())   # the invalid AQ… text was checked and skipped
        finally:
            li.read_clipboard, li.time.sleep = saved


if __name__ == "__main__":
    unittest.main()
