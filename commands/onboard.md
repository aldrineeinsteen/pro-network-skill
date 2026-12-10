---
description: First-run setup: profile, LinkedIn API app, audience segments, CV, pillars, swipe file, first campaign
argument-hint: ""
---

Run the onboarding flow from `CLAUDE.md` §12, one step at a time, and confirm each step before moving on.

1. **Profile.** If `config/profile.md` is missing, offer two routes: the owner copies `config/profile.example.md` and fills it in, or Claude interviews them in **no more than 8 questions** (identity + LinkedIn URL, positioning, experience and domains, publicly sayable names, never-mention list, voice + 3 "most me" posts, career goal, off-limits topics) and writes `config/profile.md`. The file is git-ignored; confirm that with `git check-ignore config/profile.md`.
2. **LinkedIn API (publishing only; optional, since without it posts are handed over as copy-ready text).** Walk the owner through:
   1. Create an app at https://www.linkedin.com/developers/apps. LinkedIn requires associating it with a LinkedIn Page the owner administers.
   2. Under **Products**, add *Sign In with LinkedIn using OpenID Connect* and *Share on LinkedIn* (both self-serve).
   3. Under **Auth**, add the redirect URL `http://localhost:8765/callback`, then put `LINKEDIN_CLIENT_ID` and `LINKEDIN_CLIENT_SECRET` in `.env` (git-ignored; confirm with `git check-ignore .env`).
   4. Run `python3 skills/campaign-engine/scripts/linkedin.py auth`, then `whoami`, and check the name matches the profile. The token lasts 60 days; the Daily Run warns 7 days before expiry. If the state repo already holds a shared session (step 7), skip this: run `state_sync.py secrets import-key --paste` instead, and the session is pulled.
   5. Optionally make a dry run: `linkedin.py post <a draft file> --owner-approved --dry-run` shows exactly what would be sent, and sends nothing.
3. **Segments.** Ask for the LinkedIn data export (Settings → Data privacy → Get a copy of your data → Connections). Once `data/linkedin-export/Connections.csv` exists, run the **pro-network-skill:connections** skill, section B.
4. **CV.** Ask for the master CV, to be saved as `data/cv/master.<ext>` (git-ignored). Don't read it into any committed file.
5. **Pillars and swipe file.** Review `content/pillars.md` with the owner. Then ask them to paste 10 high-performing posts they admire from their feed, and classify each into `content/swipe-file/` as in its README (excerpt + structure, not the full text). Add the owner's own top posts from their first analytics export (**pro-network-skill:analytics-retro**).
6. **First campaign and schedule.** Propose the default campaign in `campaigns/2026-12-agentic-ai-banking/plan.md` (or `/pro-network-skill:plan-campaign`). Offer two scheduled tasks, and **create them only after the owner agrees**:
   - the weekday 07:40 Europe/London Daily Run (prompt: *"Run the pro-network-skill daily run"*), which prepares the pack;
   - the publisher at `posting.time` on posting days (prompt: *"Publish approved LinkedIn posts that are due"*), which publishes only text the owner has already approved.
7. **Cloud Daily Run (if the owner wants it in the cloud).** With the owner's go-ahead for each step:
   1. Create a **private** repo for state (e.g. `gh repo create <owner>/pro-network-private --private`). Never use this public repo.
   2. Set `state.mode: private-repo` and `state.repo` in `config/preferences.yaml`, then run `python3 scripts/state_sync.py push` from the Mac to seed it (profile, tracker, pipeline, logs; the CV and LinkedIn export stay local).
   3. **Shared LinkedIn session.** On the Mac where the owner signed in, run `python3 scripts/state_sync.py secrets init`. It stores a vault key in the macOS Keychain and pushes the session, encrypted, to the state repo. Ask the owner to run `secrets show-key --copy` themselves (never print the key into the conversation). On each other device they run `secrets import-key --paste`.
   4. In the cloud environment: give Claude's GitHub access to both repos. Add the vault key as the environment secret `PRO_NETWORK_SECRETS_KEY` (the owner pastes it; it doesn't expire). Remove any old `LINKEDIN_ACCESS_TOKEN` secrets. Connect Gmail/Outlook for job alerts, and optionally set `PRO_NETWORK_STATE_REPO`.
   5. Create the two cloud scheduled tasks (the `schedule` skill): Daily Run at 07:40 and the publisher at `posting.time`, weekdays, Europe/London.
   6. Do a dry run with `/pro-network-skill:daily` in a cloud session and check that the pack, `linkedin.py token-status` (it should show the shared token) and the push work.

Arguments: $ARGUMENTS
