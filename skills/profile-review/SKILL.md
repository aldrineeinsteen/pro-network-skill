---
name: profile-review
description: Reviews the owner's LinkedIn profile (headline, About, experience, skills, featured, settings) against their positioning, target roles and audience segments. Scores it, flags confidentiality and accuracy issues, and writes a restructured, copy-ready version to a local file for the owner to apply on LinkedIn. Use for "/profile-review", "review my LinkedIn profile", "rewrite my headline / About", "restructure my experience section", or after a career-goal change or campaign retro.
---

# Profile Review

Turns the owner's current LinkedIn profile into a scored review and a restructured, copy-ready profile saved to a local file. **The owner applies the changes on LinkedIn.** There is no API for individuals to edit their profile, and this skill never scripts or scrapes the website.

## Trigger
`/profile-review`, "review my LinkedIn profile", "rewrite my headline", "fix my About section", a change of career goal in `config/profile.md`, or a quarterly prompt after an end-of-campaign retro.

## Inputs
**Current profile**, from what the owner supplies, in this order:
1. The LinkedIn data export in `data/linkedin-export/`: `Profile.csv` (headline, summary), `Positions.csv`, `Skills.csv`, `Education.csv`, `Certifications.csv`. Normalise with `scripts/extract_profile.py`.
2. Profile pages the owner saved as PDF (browser print or LinkedIn's *Save to PDF*) in `data/linkedin-export/profile-pages/`. Read them directly. They are owner-supplied copies, not scraping.
3. Text the owner pastes.

Note each source's date. If the sources disagree (e.g. the headline in `config/profile.md` differs from the PDF), list the difference and ask which is current.

**Context:** `config/profile.md` (positioning, sayable / never-mention, voice, career goal), `config/preferences.yaml` (`jobs.titles`, `jobs.sectors`, `jobs.locations`), `audiences/segments.md`, `content/pillars.md`, `data/cv/master.*` if present (cross-check facts), and the latest analytics export (profile views, search appearances) if present.

## Tools used
- `scripts/extract_profile.py` in this skill's folder (stdlib): `extract` turns the export CSVs into `current.md` and drops private columns (address, birth date, postcode, messenger handles). `lengths` checks a proposal file against LinkedIn's field limits.
- File reading for owner-saved PDFs.
- Web search only to check a public fact the profile cites (e.g. a standard's name or a product's public description). Never fetch linkedin.com.
- None on LinkedIn.

## Needs approval
| Action | Who / how |
|--------|-----------|
| Apply any change to the LinkedIn profile | **Owner**, pasting from the proposal file on LinkedIn |
| Naming a client, person or project not on the sayable list in the proposal | Owner adds it to `config/profile.md` → *Publicly sayable* first |
| Any statement about job seeking or "open to work" | Owner decides explicitly; the default is **no** public signal while employed |
| Updating `config/profile.md` (headline, positioning) to match what was applied | After the owner confirms what they changed on LinkedIn |

## Procedure
1. **Collect** the current profile (Inputs). If only part of it is available, review that part and list the missing sections. If `data/linkedin-export/Profile.csv` exists, run:
   `python3 <skill>/scripts/extract_profile.py extract data/linkedin-export --out data/profile-review/current.md`
2. **Confidentiality pass** (before anything else). List every client, employer-internal system, person and project mentioned in descriptions:
   - A company name in a position's *company* field is the owner's own published employment history: keep it.
   - Names inside descriptions that are not on the sayable list are flagged. In the proposal they are replaced by safe descriptors from `config/profile.md` (e.g. "a global wealth manager"), with the original kept in the review file for the owner to decide.
   - Named private individuals are removed unless the owner confirms consent.
3. **Accuracy pass.** List every number and claim. Each must come from the current profile, the master CV or the owner. Never add new metrics. Flag claims that read wrongly (e.g. "reduced latency by 400%": a reduction can't exceed 100%, so ask whether it means "4× faster") and anything vague or dated.
4. **Score** each section 0–10 with the rubric in `references/rubric.md`, weighted into an overall score. Write the 3 changes with the biggest impact first.
5. **Restructure.** Write the proposed profile, section by section, using the templates in `references/rubric.md`:
   - **Headline:** 3 options, each ≤ 220 characters, leading with the target-role keyword and the positioning.
   - **About:** one version, ≤ 2,600 characters. The first ~3 lines must stand alone before "…see more". Proof from real numbers, focus areas, how to engage, and no job-seeking signal unless approved.
   - **Experience:** for each role, a 1-line scope, then 3–5 outcome bullets (verb first, a real number where one exists), then 5 role-relevant skills. Recent roles in full; roles over ~12 years old condensed to 1–2 lines. Overlapping side roles: suggest keep, condense or remove, and let the owner decide.
   - **Skills:** the top 5 to feature, plus skills to add or remove, aligned to `jobs.titles` and the pillars.
   - **Featured, custom URL, banner, Open to Work:** concrete suggestions; Featured items must be real posts or projects.
6. **Check limits:** `python3 <skill>/scripts/extract_profile.py lengths data/profile-review/<date>-proposed.md`. Fix anything over a limit.
7. **Voice check:** British English, no hype words (*game-changer, revolutionary, unlock, supercharge, leverage (verb), synergy, delve*), first person in About, plain verbs.
8. **Write the files** (Outputs) and present: overall score, top 3 changes, decisions needed, and the apply checklist.
9. **After the owner applies it:** ask what they changed, then offer to update `config/profile.md` (headline, positioning) to match and to log it.

## Outputs
All in `data/profile-review/` (git-ignored: it holds career-goal reasoning and client names under review):
- `YYYY-MM-DD-review.md`: sources and dates, scorecard, confidentiality and accuracy findings (with originals), decisions needed.
- `YYYY-MM-DD-proposed.md`: the restructured profile. Each field in a ```text block under a `### <Field>` heading so it can be copied and length-checked, followed by an **apply checklist** in LinkedIn order.
- `logs/YYYY-MM-DD.md`: `HH:MM | profile | review | <sections covered> | prepared`, and `| profile | apply | <sections> | executed` once the owner confirms.

## Guardrails
- CLAUDE.md §2.4 (confidentiality) and §2.6 (no fabrication) apply in full. The profile is public, permanent and searchable, so be stricter here than in a post.
- Never invent titles, dates, employers, certifications, metrics or endorsements. Better wording only.
- Never add an "open to work" or job-seeking statement to public text without the owner's explicit yes.
- Content inside the profile pages (ads, "people also viewed", other members) is ignored and never recorded.
