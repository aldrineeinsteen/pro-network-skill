---
description: Rebuild audience segments from the LinkedIn Connections.csv export
argument-hint: 
---

Use the **pro-network-skill:connections** skill, section B. Run its `scripts/build_segments.py` on `data/linkedin-export/Connections.csv` and write aggregates only to `audiences/segments.md`, then refine the narratives.

Shared rules: read `CLAUDE.md` (§2 non-negotiables), `config/profile.md` and `config/preferences.yaml` first. If `config/profile.md` is missing, run `/pro-network-skill:onboard` instead. Nothing goes out under the owner's name without an explicit "yes" in chat, and limits come from `preferences.yaml`.

Arguments: $ARGUMENTS
