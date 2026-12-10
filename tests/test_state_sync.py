"""Tests for scripts/state_sync.py using throwaway local git repos."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "state_sync.py"


def git(*args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


class StateSyncTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        # A bare "private" remote seeded with one profile file.
        self.remote = base / "private.git"
        git("init", "--quiet", "--bare", str(self.remote), cwd=base)
        seed = base / "seed"
        git("clone", "--quiet", str(self.remote), str(seed), cwd=base)
        (seed / "config").mkdir()
        (seed / "config" / "profile.md").write_text("# fictional profile\n")
        (seed / "logs").mkdir()
        (seed / "logs" / "2026-12-09.md").write_text("# log\n")
        self._commit(seed, "seed")
        git("push", "--quiet", "origin", "HEAD", cwd=seed)

        # A "public" workspace with the real .gitignore.
        self.ws = base / "workspace"
        self.ws.mkdir()
        git("init", "--quiet", cwd=self.ws)
        (self.ws / ".gitignore").write_text((REPO / ".gitignore").read_text())
        self.state_dir = base / "state"
        self.env = {**os.environ, "PRO_NETWORK_ROOT": str(self.ws),
                    "PRO_NETWORK_STATE_REPO": str(self.remote), "PRO_NETWORK_STATE_DIR": str(self.state_dir),
                    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}

    def tearDown(self):
        self.tmp.cleanup()

    def _commit(self, cwd, msg):
        git("add", "-A", cwd=cwd)
        git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "--quiet", "-m", msg, cwd=cwd)

    def run_sync(self, cmd):
        return subprocess.run([sys.executable, str(SCRIPT), cmd], env=self.env, capture_output=True, text=True)

    def test_pull_then_push_round_trip(self):
        res = self.run_sync("pull")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual((self.ws / "config" / "profile.md").read_text(), "# fictional profile\n")
        self.assertTrue((self.ws / "logs" / "2026-12-09.md").exists())

        (self.ws / "logs" / "2026-12-10.md").write_text("# today\n")
        (self.ws / "data").mkdir()
        (self.ws / "data" / "jobs.csv").write_text("date_found,company\n")
        res = self.run_sync("push")
        self.assertEqual(res.returncode, 0, res.stderr)

        check = Path(self.tmp.name) / "check"
        git("clone", "--quiet", str(self.remote), str(check), cwd=Path(self.tmp.name))
        self.assertTrue((check / "logs" / "2026-12-10.md").exists())
        self.assertTrue((check / "data" / "jobs.csv").exists())

    def test_synced_files_never_tracked_in_workspace(self):
        self.run_sync("pull")
        out = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=self.ws,
                             capture_output=True, text=True).stdout
        self.assertNotIn("profile.md", out)
        self.assertNotIn("logs/2026-12-09.md", out)

    def test_push_refuses_public_remote(self):
        self.run_sync("pull")
        git("remote", "add", "origin", str(self.remote), cwd=self.ws)  # same remote as state repo
        res = self.run_sync("push")
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("Refusing", res.stderr + res.stdout)

    def test_pull_uses_an_attached_clone_wherever_it_is(self):
        # A cloud task clones attached repos itself, possibly via a local git proxy URL.
        base = Path(self.tmp.name)
        owned = base / "fictional-owner" / "private.git"
        git("clone", "--quiet", "--bare", str(self.remote), str(owned), cwd=base)
        attached = base / "attached-somewhere"
        git("clone", "--quiet", str(owned), str(attached), cwd=base)
        env = {k: v for k, v in self.env.items() if k != "PRO_NETWORK_STATE_DIR"}
        env["PRO_NETWORK_STATE_REPO"] = "https://github.com/fictional-owner/private.git"
        res = subprocess.run([sys.executable, str(SCRIPT), "status"], env=env, capture_output=True, text=True)
        self.assertIn(f"state dir: {attached}", res.stdout)
        res = subprocess.run([sys.executable, str(SCRIPT), "pull"], env=env, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual((self.ws / "config" / "profile.md").read_text(), "# fictional profile\n")
        self.assertFalse((base / "pro-network-private").exists())   # no second clone made

    def test_repo_slug_matches_every_url_form(self):
        sys.path.insert(0, str(REPO / "scripts"))
        import state_sync
        forms = ["https://github.com/Owner/Private.git", "git@github.com:owner/private.git",
                 "http://local_proxy@127.0.0.1:41437/git/owner/private", "/tmp/x/owner/private.git/"]
        self.assertEqual({state_sync._repo_slug(f) for f in forms}, {"owner/private"})

    def test_pull_without_repo_configured(self):
        env = {k: v for k, v in self.env.items() if k != "PRO_NETWORK_STATE_REPO"}
        res = subprocess.run([sys.executable, str(SCRIPT), "pull"], env=env, capture_output=True, text=True)
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("No state repo configured", res.stderr + res.stdout)


if __name__ == "__main__":
    unittest.main()
