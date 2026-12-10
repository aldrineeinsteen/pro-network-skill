#!/usr/bin/env python3
"""Encrypted LinkedIn session for sharing across devices and cloud runs.

Sign in once on any device (`/pro-network-skill:setup`, i.e. `linkedin.py login`). The session
(the 60-day token, plus app credentials if you use `auth`) is encrypted with a vault key and stored in the PRIVATE
state repo as `secrets/linkedin.env.enc`. Each other device, and each cloud run,
decrypts it into its own git-ignored `.env`. A device needs only the vault key,
which does not expire, so you don't sign in again per device.

Where the vault key is read from, first match wins:
  1. PRO_NETWORK_SECRETS_KEY env var   (cloud environments: add it as a secret)
  2. macOS Keychain, service "pro-network-skill", account "secrets-key"
  3. ~/.config/pro-network-skill/secrets.key (chmod 600), or PRO_NETWORK_KEY_FILE
PRO_NETWORK_KEY_STORE=keychain|file picks where `init`/`import-key` store it.

Cipher (standard library only, so it runs anywhere Python 3.9+ does):
encrypt-then-MAC with HMAC-SHA256 throughout. Separate encryption and MAC keys
are derived from the 256-bit vault key. The keystream is HMAC(enc_key, nonce || counter)
with a random 128-bit nonce. The tag is HMAC(mac_key, magic || nonce || ciphertext)
and is checked in constant time before anything is decrypted.

The CLI lives in state_sync.py (`state_sync.py secrets ...`).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

MAGIC = b"PNS1"
NONCE_LEN, TAG_LEN = 16, 32
KEY_PREFIX = "pns1."
KEYCHAIN_SERVICE, KEYCHAIN_ACCOUNT = "pro-network-skill", "secrets-key"
BUNDLE_REL = "secrets/linkedin.env.enc"

TOKEN_KEYS = ("LINKEDIN_ACCESS_TOKEN", "LINKEDIN_TOKEN_EXPIRES_AT", "LINKEDIN_PERSON_URN")
APP_KEYS = ("LINKEDIN_CLIENT_ID", "LINKEDIN_CLIENT_SECRET")
SYNC_KEYS = TOKEN_KEYS + APP_KEYS


class VaultError(Exception):
    pass


# --------------------------------------------------------------------------- cipher
def _subkeys(key: bytes) -> tuple[bytes, bytes]:
    enc = hmac.new(key, b"pro-network-skill/enc/v1", hashlib.sha256).digest()
    mac = hmac.new(key, b"pro-network-skill/mac/v1", hashlib.sha256).digest()
    return enc, mac


def _keystream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        out += hmac.new(enc_key, nonce + counter.to_bytes(8, "big"), hashlib.sha256).digest()
        counter += 1
    return bytes(out[:length])


def encrypt(key: bytes, plaintext: bytes) -> str:
    enc_key, mac_key = _subkeys(key)
    nonce = secrets.token_bytes(NONCE_LEN)
    ct = bytes(a ^ b for a, b in zip(plaintext, _keystream(enc_key, nonce, len(plaintext))))
    tag = hmac.new(mac_key, MAGIC + nonce + ct, hashlib.sha256).digest()
    armoured = base64.b64encode(MAGIC + nonce + ct + tag).decode()
    lines = [armoured[i:i + 76] for i in range(0, len(armoured), 76)]
    return "# pro-network-skill encrypted secrets (v1). Do not edit by hand.\n" + "\n".join(lines) + "\n"


def decrypt(key: bytes, text: str) -> bytes:
    body = "".join(ln.strip() for ln in text.splitlines() if ln.strip() and not ln.startswith("#"))
    try:
        raw = base64.b64decode(body, validate=True)
    except ValueError as e:
        raise VaultError("secrets file is not valid base64") from e
    if len(raw) < len(MAGIC) + NONCE_LEN + TAG_LEN or not raw.startswith(MAGIC):
        raise VaultError("secrets file has an unknown format")
    nonce = raw[len(MAGIC):len(MAGIC) + NONCE_LEN]
    ct, tag = raw[len(MAGIC) + NONCE_LEN:-TAG_LEN], raw[-TAG_LEN:]
    enc_key, mac_key = _subkeys(key)
    if not hmac.compare_digest(tag, hmac.new(mac_key, MAGIC + nonce + ct, hashlib.sha256).digest()):
        raise VaultError("wrong vault key, or the secrets file was changed")
    return bytes(a ^ b for a, b in zip(ct, _keystream(enc_key, nonce, len(ct))))


# --------------------------------------------------------------------------- key
def new_key() -> str:
    return KEY_PREFIX + base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip("=")


def parse_key(text: str) -> bytes:
    text = text.strip()
    if not text.startswith(KEY_PREFIX):
        raise VaultError(f"vault key must start with {KEY_PREFIX!r}")
    body = text[len(KEY_PREFIX):]
    try:
        key = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))
    except ValueError as e:
        raise VaultError("vault key is not valid base64") from e
    if len(key) != 32:
        raise VaultError("vault key must be 32 bytes")
    return key


def _key_file() -> Path:
    return Path(os.environ.get("PRO_NETWORK_KEY_FILE", Path.home() / ".config" / "pro-network-skill" / "secrets.key"))


def _use_keychain() -> bool:
    store = os.environ.get("PRO_NETWORK_KEY_STORE", "")
    if store:
        return store == "keychain"
    return sys.platform == "darwin" and shutil.which("security") is not None


def load_key() -> tuple[str, str] | None:
    """Return (key text, where it came from), or None if this device has no key."""
    if os.environ.get("PRO_NETWORK_SECRETS_KEY"):
        return os.environ["PRO_NETWORK_SECRETS_KEY"].strip(), "env PRO_NETWORK_SECRETS_KEY"
    if _use_keychain():
        res = subprocess.run(["security", "find-generic-password", "-s", KEYCHAIN_SERVICE,
                              "-a", KEYCHAIN_ACCOUNT, "-w"], capture_output=True, text=True)
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip(), "macOS Keychain"
    f = _key_file()
    if f.is_file():
        return f.read_text(encoding="utf-8").strip(), str(f)
    return None


def store_key(key_text: str) -> str:
    parse_key(key_text)  # validate before storing
    if _use_keychain():
        # Fed through `security -i` on stdin so the key never appears in a process list.
        cmd = (f"add-generic-password -U -s {KEYCHAIN_SERVICE} -a {KEYCHAIN_ACCOUNT} "
               f"-l pro-network-skill-vault -w {key_text}\n")
        res = subprocess.run(["security", "-i"], input=cmd, capture_output=True, text=True)
        if res.returncode != 0:
            raise VaultError(f"could not write to the macOS Keychain: {res.stderr.strip()}")
        return "macOS Keychain"
    f = _key_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.touch(mode=0o600, exist_ok=True)
    os.chmod(f, 0o600)
    f.write_text(key_text + "\n", encoding="utf-8")
    return str(f)


# --------------------------------------------------------------------------- .env + bundle
def read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            m = re.match(r"\s*([A-Z0-9_]+)\s*=\s*(.*)\s*$", line)
            if m and not line.lstrip().startswith("#"):
                values[m.group(1)] = m.group(2).strip().strip('"').strip("'")
    return values


def write_env_file(path: Path, updates: dict[str, str]) -> None:
    """Set keys in .env, keeping its other lines. The file is created 0600."""
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    lines = [ln for ln in lines if ln.split("=", 1)[0].strip() not in updates]
    lines += [f"{k}={v}" for k, v in updates.items()]
    path.touch(mode=0o600, exist_ok=True)
    os.chmod(path, 0o600)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def session_values(values: dict[str, str]) -> dict[str, str]:
    return {k: values[k] for k in SYNC_KEYS if values.get(k)}


def expiry(values: dict[str, str]) -> float:
    """Token expiry as epoch seconds; 0 when there is no token."""
    if not values.get("LINKEDIN_ACCESS_TOKEN"):
        return 0.0
    try:
        return float(values.get("LINKEDIN_TOKEN_EXPIRES_AT") or 0)
    except ValueError:
        return 0.0


def days_left(values: dict[str, str]) -> float | None:
    exp = expiry(values)
    return round((exp - time.time()) / 86400, 1) if exp else None


def merge(base: dict[str, str], incoming: dict[str, str], replace_app: bool) -> dict[str, str]:
    """Merge two sessions. The token with the later expiry wins, as a unit, so an
    older token never overwrites a newer one. App credentials from `incoming`
    replace those in `base` (replace_app) or only fill gaps."""
    out = session_values(base)
    inc = session_values(incoming)
    if expiry(inc) > expiry(out):
        for k in TOKEN_KEYS:
            out.pop(k, None)
        out.update({k: inc[k] for k in TOKEN_KEYS if k in inc})
    out.update({k: inc[k] for k in APP_KEYS if k in inc and (replace_app or k not in out)})
    return out


def read_bundle(path: Path, key: bytes) -> dict[str, str]:
    if not path.is_file():
        return {}
    data = json.loads(decrypt(key, path.read_text(encoding="utf-8")))
    return session_values(data.get("values", {}))


def write_bundle(path: Path, key: bytes, values: dict[str, str]) -> None:
    payload = {"v": 1, "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
               "values": session_values(values)}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(encrypt(key, json.dumps(payload).encode()), encoding="utf-8")
