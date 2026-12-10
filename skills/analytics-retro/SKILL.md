---
name: analytics-retro
description: Measures LinkedIn performance from the owner's LinkedIn analytics export (.xlsx) and runs retrospectives. Weekly, it gives 3 specific actions. At the end of a campaign, it builds a per-day results table, finds the best and worst flavours and hooks, says what to repeat and drop, recommends the next topic, and proposes Post-or-Not weight changes. Use for "/retro", "how did this week go", "campaign retro", "which posts worked", "here's my analytics export".
---

# Analytics & Retro

Closes the loop: numbers in, decisions out. **Every recommendation names the post, the number and the action.** Numbers come only from LinkedIn's own analytics export or from the owner. LinkedIn does not let individual members read post analytics through its self-serve API.

## Trigger
- **Measure:** a new export appears in `data/linkedin-analytics/`, or the owner pastes numbers for a post.
- **Weekly:** `/retro` on a Friday or Monday, or "how did this week go?".
- **End of campaign:** `/retro campaign`, or day 10 has been published for ≥ 48 h.

## Inputs
- **LinkedIn analytics export** (the owner downloads it): LinkedIn → Analytics → Content (or a post's "View analytics") → **Export**, choosing a date range that covers the posts. Saved to `data/linkedin-analytics/YYYY-MM-DD.xlsx` (git-ignored).
- Optional: numbers the owner pastes from a post's analytics page (impressions, reactions, comments, reposts, profile views, new followers).
- Commenters' headlines, if the owner pastes them, for segmenting who responded.
- The active or just-finished `campaigns/<id>/plan.md` (post URNs, flavours, segments, hooks) and the publish queue `data/linkedin-posts.jsonl` (publish times and URNs).
- `campaigns/<id>/drafts/` (Post-or-Not scores given before publishing), `config/preferences.yaml` (`post_or_not.weights`), `audiences/segments.md`, `data/jobs.csv`.

## Tools used
- `scripts/parse_analytics_export.py` in this skill's folder (stdlib only): `python3 <skill>/scripts/parse_analytics_export.py data/linkedin-analytics/<file>.xlsx [--json]`. It finds overview figures, daily series and per-post rows (URL, publish date, impressions, engagements) whatever the sheet layout.
- None on LinkedIn. If there is no export and no pasted numbers, ask for one in one line and report "n/a".

## Needs approval
None to report. **Changing `post_or_not.weights` in `config/preferences.yaml` needs the owner's explicit yes**, and the weights must still sum to 100.

## Procedure

### Measure (per post, ≥ 48 h after publishing)
1. Parse the newest export. Match posts to campaign slots by URN or URL (the URN's numeric id appears in the post URL) and, failing that, by publish date + time from the queue.
2. Record impressions, engagements and engagement rate (engagements ÷ impressions), plus reactions, comments, reposts, profile views and new followers where the export or the owner provides them.
3. If the owner pasted commenter headlines, classify them into segments and record **counts by segment only**, no names.
4. Write a `Results` sub-section under the day in `plan.md` and set status → `measured`.

### Weekly
1. From the export: this week vs last week for impressions, engagements, members reached and new followers.
2. Rank the week's posts by engagement rate and by comments from the primary segment (where known).
3. Write **3 specific actions**, each tied to evidence, e.g. "Day 3's how-to had 2.1× Day 2's engagement rate → make Day 8 a how-to, not a framework."
4. Add the jobs signal if available: profile views by day vs recruiter messages and applications that week.

### End of campaign
1. Build the per-day table (format below).
2. Find the best and worst **flavour**, the best **hook** (by impressions), the best **segment response**, and the best **posting time** if times varied.
3. **Prediction check:** correlate each Post-or-Not dimension score with engagement rate across the 10 posts (Spearman rank; with n = 10 treat it as indicative only). If a dimension clearly predicted performance (|ρ| ≥ 0.6) or clearly didn't (|ρ| ≤ 0.1 with a large weight), propose a weight change of at most ±5 points per dimension, still summing to 100. **The owner approves before `preferences.yaml` changes.**
4. Write **What to repeat**, **What to drop**, and the **Next topic recommendation** (with 2 alternatives), using research's topic scoring.
5. Save to `campaigns/<id>/retro.md` and offer `/plan-campaign`.

## Outputs
`campaigns/<id>/retro.md`:
```markdown
# Retro: <campaign title> (<start>–<end>)
| Day | Title | Flavour | Format | Impr. | Eng. rate | Comments | Profile views | New followers | Top commenter segment | P-o-N score |
|-----|-------|---------|--------|------:|----------:|---------:|--------------:|--------------:|----------------------|------------:|

## Best / worst
## What to repeat
## What to drop
## Post-or-Not calibration (proposed weights, ρ per dimension)
## Next topic (recommended + 2 alternatives)
```
Weekly reports go into the week's Friday log, with the 3 actions also in the next Daily Run pack.

## Guardrails
- Report only real numbers from the export or the owner. Never estimate a missing metric. Mark it "n/a".
- Commenters are aggregated by segment. Never write their names in committed files.
- Recommendations stay inside the pillars and CLAUDE.md §2.
