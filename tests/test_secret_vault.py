"""Tests for the shared, encrypted LinkedIn session (scripts/secret_vault.py + state_sync.py secrets).

Never touches the real Keychain: every subprocess gets PRO_NETWORK_KEY_STORE=file and a temp key file.
"""
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
import secret_vault as vault  # noqa: E402

SYNC = REPO / "scripts" / "state_sync.py"
LINKEDIN = REPO / "skills" / "campaign-engine" / "scripts" / "linkedin.py"


def git(*args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


def session(token="tok-A", days=50):
    return {"LINKEDIN_ACCESS_TOKEN": token, "LINKEDIN_TOKEN_EXPIRES_AT": str(int(time.time() + days * 86400)),
            "LINKEDIN_PERSON_URN": "urn:li:person:fictional", "LINKEDIN_CLIENT_ID": "cid",
            "LINKEDIN_CLIENT_SECRET": "csecret"}


class CipherTests(unittest.TestCase):
    def setUp(self):
        self.key = vault.parse_key(vault.new_key())

    def test_round_trip(self):
        for size in (0, 1, 31, 32, 33, 1000):
            pt = os.urandom(size)
            self.assertEqual(vault.decrypt(self.key, vault.encrypt(self.key, pt)), pt)

    def test_same_plaintext_encrypts_differently(self):
        self.assertNotEqual(vault.encrypt(self.key, b"x"), vault.encrypt(self.key, b"x"))

    def test_wrong_key_and_tampering_are_rejected(self):
        blob = vault.encrypt(self.key, b"secret token")
        with self.assertRaises(vault.VaultError):
            vault.decrypt(vault.parse_key(vault.new_key()), blob)
        lines = blob.splitlines()
        body = lines[1]
        lines[1] = body[:10] + ("A" if body[10] != "A" else "B") + body[11:]
        with self.assertRaises(vault.VaultError):
            vault.decrypt(self.key, "\n".join(lines))

    def test_key_format_is_checked(self):
        for bad in ("", "abc", "pns1.AAAA", "xx." + vault.new_key()[5:]):
            with self.assertRaises(vault.VaultError):
                vault.parse_key(bad)

    def test_merge_keeps_the_newer_token(self):
        old, new = session("old", 5), session("new", 55)
        self.assertEqual(vault.merge(new, old, replace_app=True)["LINKEDIN_ACCESS_TOKEN"], "new")
        self.assertEqual(vault.merge(old, new, replace_app=False)["LINKEDIN_ACCESS_TOKEN"], "new")
        local = {"LINKEDIN_CLIENT_ID": "mine"}
        self.assertEqual(vault.merge(local, new, replace_app=False)["LINKEDIN_CLIENT_ID"], "mine")
        self.assertEqual(vault.merge(new, local, replace_app=True)["LINKEDIN_CLIENT_ID"], "mine")


class SharedSessionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.remote = self.base / "private.git"
        git("init", "--quiet", "--bare", str(self.remote), cwd=self.base)
        seed = self.base / "seed"
        git("clone", "--quiet", str(self.remote), str(seed), cwd=self.base)
        (seed / "README.md").write_text("state\n")
        git("add", "-A", cwd=seed)
        git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "--quiet", "-m", "seed", cwd=seed)
        git("push", "--quiet", "origin", "HEAD", cwd=seed)
        self.key = vault.new_key()

    def tearDown(self):
        self.tmp.cleanup()

    def device(self, name, key=None):
        """A workspace + state clone + key file standing in for one device."""
        ws = self.base / name
        ws.mkdir()
        git("init", "--quiet", cwd=ws)
        (ws / ".gitignore").write_text((REPO / ".gitignore").read_text())
        env = {k: v for k, v in os.environ.items() if not k.startswith(("LINKEDIN_", "PRO_NETWORK_"))}
        env.update({"PRO_NETWORK_ROOT": str(ws), "PRO_NETWORK_STATE_REPO": str(self.remote),
                    "PRO_NETWORK_STATE_DIR": str(self.base / f"{name}-state"),
                    "PRO_NETWORK_KEY_STORE": "file", "PRO_NETWORK_KEY_FILE": str(self.base / f"{name}.key"),
                    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"})
        if key:
            env["PRO_NETWORK_SECRETS_KEY"] = key
        return ws, env

    def sh(self, env, *args, script=SYNC, stdin=None):
        return subprocess.run([sys.executable, str(script), *args], env=env, capture_output=True, text=True,
                              input=stdin, cwd=env["PRO_NETWORK_ROOT"])

    def remote_file(self):
        check = self.base / f"check{time.monotonic_ns()}"
        git("clone", "--quiet", str(self.remote), str(check), cwd=self.base)
        return check / vault.BUNDLE_REL

    def test_sign_in_once_then_another_device_pulls(self):
        mac, env_a = self.device("mac", self.key)
        vault.write_env_file(mac / ".env", session("tok-A"))
        self.sh(env_a, "pull")
        res = self.sh(env_a, "push")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("saved, encrypted", res.stdout)
        stored = self.remote_file().read_text()
        self.assertNotIn("tok-A", stored)
        self.assertNotIn("csecret", stored)

        cloud, env_b = self.device("cloud", self.key)
        res = self.sh(env_b, "pull")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("restored into .env", res.stdout)
        got = vault.read_env_file(cloud / ".env")
        self.assertEqual(got["LINKEDIN_ACCESS_TOKEN"], "tok-A")
        self.assertEqual(stat.S_IMODE((cloud / ".env").stat().st_mode), 0o600)
        self.assertNotIn(".env", subprocess.run(["git", "status", "--porcelain"], cwd=cloud,
                                                capture_output=True, text=True).stdout)

    def test_older_token_never_replaces_newer(self):
        mac, env_a = self.device("mac", self.key)
        vault.write_env_file(mac / ".env", session("new", 55))
        self.sh(env_a, "pull")
        self.sh(env_a, "push")
        laptop, env_b = self.device("laptop", self.key)
        vault.write_env_file(laptop / ".env", session("old", 5))
        res = self.sh(env_b, "secrets", "push")   # the stale device tries to push
        self.assertIn("already up to date", res.stdout)
        res = self.sh(env_b, "pull")
        self.assertEqual(vault.read_env_file(laptop / ".env")["LINKEDIN_ACCESS_TOKEN"], "new")
        self.assertEqual(vault.read_bundle(self.remote_file(), vault.parse_key(self.key))["LINKEDIN_ACCESS_TOKEN"],
                         "new")

    def test_wrong_or_missing_key_does_not_break_the_run_or_the_bundle(self):
        mac, env_a = self.device("mac", self.key)
        vault.write_env_file(mac / ".env", session("tok-A"))
        self.sh(env_a, "pull")
        self.sh(env_a, "push")
        before = self.remote_file().read_text()

        other, env_b = self.device("other", vault.new_key())
        res = self.sh(env_b, "pull")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("wrong vault key", res.stdout)
        vault.write_env_file(other / ".env", session("tok-B", 58))
        res = self.sh(env_b, "push")
        self.assertIn("not saved", res.stdout)
        self.assertEqual(self.remote_file().read_text(), before)

        nokey, env_c = self.device("nokey")
        res = self.sh(env_c, "pull")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("no vault key", res.stdout)

    def test_init_import_and_show_key(self):
        mac, env_a = self.device("mac")
        vault.write_env_file(mac / ".env", session("tok-A"))
        res = self.sh(env_a, "secrets", "init")
        self.assertEqual(res.returncode, 0, res.stderr)
        key_file = Path(env_a["PRO_NETWORK_KEY_FILE"])
        self.assertEqual(stat.S_IMODE(key_file.stat().st_mode), 0o600)
        self.assertNotIn(key_file.read_text().strip(), res.stdout)   # never echoed
        self.assertNotEqual(self.sh(env_a, "secrets", "init").returncode, 0)   # refuses to replace silently

        res = self.sh(env_a, "secrets", "show-key")   # not a terminal: refuses
        self.assertNotEqual(res.returncode, 0)
        self.assertNotIn(key_file.read_text().strip(), res.stdout + res.stderr)

        laptop, env_b = self.device("laptop")
        res = self.sh(env_b, "secrets", "init")   # a shared session exists: must import, not init
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("import-key", res.stderr)
        res = self.sh(env_b, "secrets", "import-key", stdin=key_file.read_text())
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(vault.read_env_file(laptop / ".env")["LINKEDIN_ACCESS_TOKEN"], "tok-A")

    def test_init_force_rotates_the_key(self):
        mac, env_a = self.device("mac")
        vault.write_env_file(mac / ".env", session("tok-A"))
        self.sh(env_a, "secrets", "init")
        old = Path(env_a["PRO_NETWORK_KEY_FILE"]).read_text().strip()
        res = self.sh(env_a, "secrets", "init", "--force")
        self.assertEqual(res.returncode, 0, res.stderr)
        new = Path(env_a["PRO_NETWORK_KEY_FILE"]).read_text().strip()
        self.assertNotEqual(old, new)
        bundle = self.remote_file()
        self.assertEqual(vault.read_bundle(bundle, vault.parse_key(new))["LINKEDIN_ACCESS_TOKEN"], "tok-A")
        with self.assertRaises(vault.VaultError):
            vault.read_bundle(bundle, vault.parse_key(old))

    def test_linkedin_client_pulls_the_shared_session_itself(self):
        mac, env_a = self.device("mac", self.key)
        vault.write_env_file(mac / ".env", session("tok-A", 40))
        self.sh(env_a, "pull")
        self.sh(env_a, "push")
        cloud, env_b = self.device("cloud", self.key)
        res = self.sh(env_b, "token-status", script=LINKEDIN)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("token expires in", res.stdout)
        self.assertEqual(vault.read_env_file(cloud / ".env")["LINKEDIN_ACCESS_TOKEN"], "tok-A")

    def test_linkedin_client_without_state_repo_is_unchanged(self):
        ws, env = self.device("solo")
        env.pop("PRO_NETWORK_STATE_REPO")
        res = self.sh(env, "token-status", script=LINKEDIN)
        self.assertEqual(res.returncode, 1)
        self.assertIn("no token", res.stdout)
        self.assertNotIn("secrets", res.stderr)


if __name__ == "__main__":
    unittest.main()
