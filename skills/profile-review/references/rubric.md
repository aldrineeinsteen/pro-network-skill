# Profile review rubric and templates

## Field limits (check with `extract_profile.py lengths`)
| Field | Limit (characters) | Shown before "…see more" |
|-------|-------------------:|--------------------------|
| Headline | 220 | everywhere your name appears; the first ~60–70 are what most people see in feeds and search |
| About | 2,600 | about the first 3 lines |
| Position title | 100 | |
| Position description | 2,000 | about the first 2–3 lines |

LinkedIn changes these occasionally. If the editor rejects text, trust the editor and update this table.

## Scorecard (0–10 each, weighted)
| Section | Weight | 9–10 looks like | 0–3 looks like |
|---------|-------:|-----------------|----------------|
| Headline | 20 | Target-role keyword first, clear niche, one proof point or outcome, ≤ 220 | Job title only, or a list of buzzwords |
| About | 20 | First 3 lines hook the target reader; proof with real numbers; focus areas; how to engage | Missing, or a CV paragraph in the third person |
| Experience: current role | 15 | Scope line + outcome bullets that match the positioning | Duties, not outcomes; generic phrasing |
| Experience: earlier roles | 10 | The arc tells one story (e.g. payments → data & AI); outcome bullets; old roles condensed | Long duty lists; typos; contradictory or unclear claims |
| Skills | 10 | Top 5 match `jobs.titles` and the pillars; no stale noise | Random order; obsolete tools on top |
| Confidentiality & accuracy | 15 | No unsayable client or person names; every number defensible | Client names, named individuals, impossible numbers |
| Featured, URL, banner | 5 | Featured shows the best recent posts/projects; custom URL; banner states the niche | Empty or default |
| Consistency | 5 | Headline, About, current role and posts all say the same thing | Each section positions differently |

Overall = Σ(score × weight) / 100. ≥ 8: polish only. 6–7.9: restructure the weak sections. < 6: full rewrite.

## Templates

### Headline (pick a shape)
- `<Target role> | <niche: what you're known for> | <proof or outcome>`
- `<Target role> at <Employer> | Helping <who> <achieve what> | <2 keywords>`

### About
```
<Line 1–3: the problem you solve for your target reader, in their words.>

<What you do now, and for whom (1 short paragraph).>

<Proof: 3–4 bullets, each a real outcome from your history.>

<Focus areas / what you write about (1 line).>

<How to engage: what conversations you welcome. No job-seeking line unless approved.>
```

### Experience entry
```
<One line: scope and context: domain, scale, team.>
• <Verb> <what> <so that / result> (<real number if one exists>)
• ...
Skills: <5 most relevant>
```

### Apply checklist (end of the proposal file)
1. Headline (Edit intro) → 2. About → 3. Current role → 4. Earlier roles, newest first → 5. Skills (reorder, top 5) → 6. Featured → 7. Banner / custom URL → 8. Open to Work settings (only if approved)
