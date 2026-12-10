---
description: Review the LinkedIn profile and write a restructured, copy-ready version to a local file
argument-hint: "[headline | about | experience | all]"
---

Use the **pro-network-skill:profile-review** skill on the sections named (default: all). Read the current profile from the LinkedIn data export, owner-saved profile PDFs in `data/linkedin-export/profile-pages/`, or pasted text. Never fetch linkedin.com.

Write the review and the proposal to `data/profile-review/`. Present the score, the top 3 changes and the decisions needed. The owner applies the changes on LinkedIn; never add a job-seeking signal without their explicit yes.

Shared rules: read `CLAUDE.md` (§2 non-negotiables), `config/profile.md` and `config/preferences.yaml` first. If `config/profile.md` is missing, run `/pro-network-skill:onboard` instead. Nothing goes out under the owner's name without an explicit "yes" in chat, and limits come from `preferences.yaml`.

Arguments: $ARGUMENTS
