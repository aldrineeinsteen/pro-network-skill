---
description: Hands-off LinkedIn sign-in for every device and cloud run (no client ID or secret): token, encryption, private-repo commit
argument-hint: "<your LinkedIn profile URL or name>"
---

Use the **pro-network-skill:campaign-engine** skill's publisher tooling (`skills/campaign-engine/scripts/linkedin.py`) and `scripts/state_sync.py`. Do every step yourself. The owner should only have to click on LinkedIn's own page. Nothing is published by this command.

`$ARGUMENTS` is the owner's LinkedIn profile URL (`https://www.linkedin.com/in/...`) or full name. If it is empty, use the profile URL in `config/profile.md`. If that is missing too, ask for one, in one line.

1. **Preflight.** Run these quietly and stop only on a failure:
   - `gh auth status`: needed to push to the private state repo. If it fails, ask the owner to run `! gh auth login`.
   - `python3 scripts/state_sync.py status`: `state repo` must be set and private. If it isn't, offer to create one (`gh repo create <owner>/pro-network-private --private`, set `state.repo` in `config/preferences.yaml`) and continue only after the owner's go-ahead.
2. **Vault key.** Run `python3 scripts/state_sync.py secrets status`:
   - No key on this device and no shared session: run `secrets init`. It creates the key in the macOS Keychain.
   - No key on this device, but a shared session exists: this is a second device. Ask the owner to run `secrets show-key --copy` on a device that has the key. Then run `secrets import-key --paste` here, which pulls the session. If the shared token has 7 or more days left, skip to step 4.
   - Key present, and the shared token has 7 or more days left: say it's already set up (name + days left), and stop unless the owner asked to renew.
3. **Sign in (the only manual part).** Run, with a 10-minute timeout:
   `python3 skills/campaign-engine/scripts/linkedin.py login --expect "$ARGUMENTS" --timeout 540`
   While it waits, tell the owner exactly this:
   > A LinkedIn page has opened. Pick your app → tick **openid**, **profile**, **w_member_social** → **Request access token** → **Allow** → **Copy token**. That's it.

   If the owner has no LinkedIn developer app yet (first time only), walk them through it before running `login`:
   - create the app at https://www.linkedin.com/developers/apps (it must be linked to a LinkedIn Page they administer);
   - under **Products**, add *Sign In with LinkedIn using OpenID Connect* and *Share on LinkedIn*.

   No client ID, secret or redirect URL is needed. The script picks up the token from the clipboard, checks it belongs to `$ARGUMENTS`, saves it to the git-ignored `.env`, clears the clipboard, and pushes the session, encrypted, to the private state repo. If it refuses because the name doesn't match, tell the owner which account LinkedIn signed in, and stop.
4. **Verify.** Run these and report the results in 3 lines:
   - `linkedin.py whoami`: the name must match `$ARGUMENTS` and `config/profile.md`;
   - `state_sync.py secrets status`: the shared session's days left;
   - `git -C <state dir> log -1 --oneline`: the commit in the private repo (`state: update LinkedIn session (encrypted)`).
5. **Cloud (only if `state.mode: private-repo` and the owner hasn't done this before).** Run `state_sync.py secrets show-key --copy`. It copies the key and never prints it. Tell the owner to paste it once into their **personal** cloud environment as `PRO_NETWORK_SECRETS_KEY`, then clear the clipboard. Later renewals don't need this step.
6. **Record.** If `$ARGUMENTS` is a profile URL and the `LinkedIn profile URL` line in `config/profile.md` is still a placeholder, fill it in. Append `HH:MM | setup | LinkedIn session renewed | <name> | executed` to `logs/YYYY-MM-DD.md`.

Guardrails:
- Never echo, log or paste the token or the vault key. Run `show-key` only with `--copy`.
- Never script, click or fetch linkedin.com (CLAUDE.md §2.3). The owner clicks on LinkedIn's page themselves.
- If the token is under 7 days from expiry, the Daily Run tells the owner to run `/pro-network-skill:setup` again. That repeats step 3 only.

Arguments: $ARGUMENTS
