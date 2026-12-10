---
description: Publish approved LinkedIn posts that are due (or one approved post now) through the official LinkedIn API
argument-hint: "[now <final draft file>]"
---

Use the **pro-network-skill:campaign-engine** skill, section C (Publisher).

- With no arguments, run `linkedin.py publish-due`. It publishes only text the owner already approved and queued, within the posting limits.
- With `now <file>`, publish that file immediately **only if the owner has just said yes to that exact text in this conversation**. Show them the text first if they haven't seen it.
- With no valid LinkedIn token, hand over the copy-ready text. Once the owner confirms they posted it, record it with `mark-posted`.

Shared rules: read `CLAUDE.md` (§2 non-negotiables), `config/profile.md` and `config/preferences.yaml` first. If `config/profile.md` is missing, run `/pro-network-skill:onboard` instead. Nothing goes out under the owner's name without an explicit "yes" in chat, and limits come from `preferences.yaml`.

Arguments: $ARGUMENTS
