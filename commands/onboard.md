---
description: First-run setup: profile, Taplio check, audience segments, CV, pillars, swipe file, first campaign
argument-hint: ""
---

Run the onboarding flow from `CLAUDE.md` §12, one step at a time, and confirm each step before moving on.

1. **Profile.** If `config/profile.md` is missing, offer two routes: the owner copies `config/profile.example.md` and fills it in, or Claude interviews them in **no more than 8 questions** (identity + LinkedIn URL, positioning, experience and domains, publicly sayable names, never-mention list, voice + 3 "most me" posts, career goal, off-limits topics) and writes `config/profile.md`. The file is git-ignored; confirm that with `git check-ignore config/profile.md`.
2. **Taplio.** Call `get_me` and check it matches the LinkedIn URL in the profile. If Taplio isn't connected, say so in one line, explain how to add the Taplio MCP server, and continue.
3. **Segments.** Ask for the LinkedIn data export (Settings → Data privacy → Get a copy of your data → Connections). Once `data/linkedin-export/Connections.csv` exists, run the **pro-network-skill:connections** skill, section B.
4. **CV.** Ask for the master CV, to be saved as `data/cv/master.<ext>` (git-ignored). Don't read it into any committed file.
5. **Pillars and swipe file.** Review `content/pillars.md` with the owner. Then build a starter swipe file of 10 high-performing posts with the **pro-network-skill:research** skill (`search_inspiration`), classified as in `content/swipe-file/README.md`.
6. **First campaign and schedule.** Propose the default campaign in `campaigns/2026-12-agentic-ai-banking/plan.md` (or `/pro-network-skill:plan-campaign`). Offer the weekday 07:40 Europe/London scheduled Daily Run (prompt: *"Run the pro-network-skill daily run"*), and **create the scheduled task only after the owner agrees**. The scheduled run prepares packs; it never publishes.
7. **Cloud Daily Run (if the owner wants it in the cloud).** With the owner's go-ahead for each step:
   1. Create a **private** repo for state (e.g. `gh repo create <owner>/pro-network-private --private`). Never use this public repo.
   2. Set `state.mode: private-repo` and `state.repo` in `config/preferences.yaml`, then run `python3 scripts/state_sync.py push` from the Mac to seed it (profile, tracker, pipeline, logs; the CV and LinkedIn export stay local).
   3. In the cloud environment: give Claude's GitHub access to both repos, connect the Taplio MCP server (and Gmail/Outlook for job alerts), and optionally set `PRO_NETWORK_STATE_REPO`.
   4. Create the cloud scheduled task (the `schedule` skill) for weekdays 07:40 Europe/London with the Daily Run prompt.
   5. Do a dry run with `/pro-network-skill:daily` in a cloud session and check that the pack and the push work.

Arguments: $ARGUMENTS
