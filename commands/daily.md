---
description: Run the daily run now: today's post, engagement, jobs, connections, one approval pack
argument-hint: 
---

Use the **pro-network-skill:campaign-engine** skill, section B (Daily Run). It calls the **pro-network-skill:research**, **pro-network-skill:post-writer**, **pro-network-skill:post-or-not**, **pro-network-skill:engagement**, **pro-network-skill:jobs**, **pro-network-skill:messaging** and **pro-network-skill:connections** skills as needed. End with exactly one approval pack. Queue approved posts with `linkedin.py approve`; everything else the owner does on LinkedIn by hand.

Shared rules: read `CLAUDE.md` (§2 non-negotiables), `config/profile.md` and `config/preferences.yaml` first. If `config/profile.md` is missing, run `/pro-network-skill:onboard` instead. Nothing goes out under the owner's name without an explicit "yes" in chat, and limits come from `preferences.yaml`.

Arguments: $ARGUMENTS
