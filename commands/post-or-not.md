---
description: Score a draft and return POST / REVISE / DON'T POST
argument-hint: <pasted draft | Taplio draft id>
---

Use the **pro-network-skill:post-or-not** skill on the pasted text or Taplio draft id (fetch it with `get_draft`). Check hard vetoes first, and return the exact output block.

Shared rules: read `CLAUDE.md` (§2 non-negotiables), `config/profile.md` and `config/preferences.yaml` first. If `config/profile.md` is missing, run `/pro-network-skill:onboard` instead. Nothing goes out under the owner's name without an explicit "yes" in chat, and limits come from `preferences.yaml`.

Arguments: $ARGUMENTS
