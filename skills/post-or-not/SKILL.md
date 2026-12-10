---
name: post-or-not
description: Scores a LinkedIn draft and returns POST, REVISE or DON'T POST. It cold-reads the draft as each audience segment, applies weighted dimensions and hard vetoes (confidentiality, unsourced stats, employer opinion, investment advice). Use for "/post-or-not", "should I post this", "score this draft", "is this good enough", a pasted draft or a Taplio draft id, and for every draft post-writer produces.
---

# Post-or-Not Evaluator

A strict editor that sits between every draft and the owner's name. **Hard vetoes are checked first**: a draft that trips one is DON'T POST whatever its score.

## Trigger
`/post-or-not` with pasted text or a Taplio draft id, "should I post this?", or automatically for each post-writer variant.

## Inputs
- The draft (pasted, a file under `campaigns/*/drafts/`, or `get_draft <id>`).
- Its research note (claims table), if it exists.
- `config/profile.md` (sayable / never-mention / off-limits), `config/preferences.yaml` (`post_or_not` thresholds and weights, `jobs.titles` for career signal).
- `audiences/segments.md`, the campaign `plan.md` (arc and the neighbouring days), this week's `search_inspiration` results if research ran.

## Tools used
- Taplio: `get_draft` (to fetch by id), `search_inspiration` (originality check, if no research note).
- If Taplio is unavailable, say so in one line and evaluate pasted text only.

## Needs approval
None. Evaluation is read-only and never changes the Taplio draft (post-writer applies the fixes).

## Procedure
1. **Hard vetoes.** Check each and record ✓ or ✗ with the offending line:
   1. Confidential or client-identifiable detail: any name, system, figure or project not on the publicly-sayable list, or a detail that would let a reader identify the client.
   2. An unsourced statistic: any number or factual claim with no matching row in the research note's claims table. Rhetorical numbers ("two kinds of architect") are fine.
   3. It could be read as employer or client opinion ("At <firm> we believe…", "our bank's policy").
   4. Political or contentious content unrelated to the pillars.
   5. Investment advice, or a claim that a named firm is or isn't compliant.
   6. Anything on the owner's off-limits list.
   7. Fabrication: a story not traceable to `content/stories/`, or an invented quote or testimonial.
   If any is ✗, the verdict is **DON'T POST**. Still score the draft, so the owner can see what else needs work.
2. **Cold read by segment.** For the primary segment and up to 2 others, write a one-line honest reaction in that segment's voice: would they stop, read and respond?
3. **Score** each dimension 0–10 (whole numbers) and apply the weights from `preferences.yaml`:

| Dimension | Default weight | 9–10 looks like | 0–3 looks like |
|-----------|---------------|-----------------|----------------|
| Audience fit | 20 | Names the segment's pain in their words | Written for "everyone" |
| Hook / stopping power | 15 | Specific tension in line 1; earns the "see more" | Throat-clearing, generic opener |
| Credibility & substance | 15 | A real insight backed by experience or a primary source | Restated common knowledge |
| Career signal | 15 | Shows the judgement of a target role (`jobs.titles`) | Could be written by anyone junior |
| Originality | 10 | Adds something top creators didn't say this week | Echoes this week's trend posts |
| Campaign fit | 10 | Advances the arc; no overlap with adjacent days | Repeats yesterday or skips the logic |
| Clarity & voice | 10 | Plain, British English, sounds like the "most me" posts | Hype words, jargon, long paragraphs |
| Timing | 5 | No clash; a good day and time | Clashes with major news, a holiday, or saturation |

   Score = Σ(score × weight) / 100, to one decimal place.
4. **Verdict:** ≥ `post_threshold` (7.5) → **POST**; ≥ `revise_threshold` (6.0) → **REVISE**; below that → **DON'T POST**. A hard veto overrides the score.
5. For REVISE, give the **top 2 fixes** (the highest weight × gap first) and **a rewritten hook**. For DON'T POST, say why and **suggest a replacement angle**.
6. Write the result into the draft file under the variant's `Post-or-Not:` line.

## Outputs
In chat, and in the draft file, exactly:
```
VERDICT: POST | REVISE | DON'T POST   (score x.x / 10)
Scores: fit x · hook x · cred x · career x · orig x · arc x · voice x · timing x
Segment reactions:
  - <segment>: <one line>
Top 2 fixes: 1) ... 2) ...
Rewritten hook: ...            (REVISE only)
Replacement angle: ...         (DON'T POST only)
Risks checked: confidentiality ✓|✗ sources ✓|✗ employer-opinion ✓|✗ politics ✓|✗ advice ✓|✗ off-limits ✓|✗ fabrication ✓|✗ tone ✓|✗
```

## Guardrails
- Be strict. A 7 means "good, ship it with one tweak", not "fine". Don't inflate scores to get a draft past the gate.
- Never soften a hard veto because the owner wants to post today. Explain it and offer the fix.
- Weights change only through **analytics-retro** with the owner's approval. Never change them here.
