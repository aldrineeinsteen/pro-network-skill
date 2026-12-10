---
description: Write 3 post variants for an idea, then score them with Post-or-Not
argument-hint: <idea> [flavour] [segment]
---

Use the **pro-network-skill:post-writer** skill on the idea, flavour and segment given (infer any that are missing, and say what you chose). Run **pro-network-skill:research** (light) first if there is no research note, and **pro-network-skill:post-or-not** on every variant. Write `-final.md` only for a POST variant the owner picks. Publishing is a separate, approved step (`/pro-network-skill:publish`).

Shared rules: read `CLAUDE.md` (§2 non-negotiables), `config/profile.md` and `config/preferences.yaml` first. If `config/profile.md` is missing, run `/pro-network-skill:onboard` instead. Nothing goes out under the owner's name without an explicit "yes" in chat, and limits come from `preferences.yaml`.

Arguments: $ARGUMENTS
