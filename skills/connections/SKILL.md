---
name: connections
description: Grows the owner's network for career progression. Each week it proposes 10 people across hiring power, peers, talent partners and amplifiers, each with a reason and a personal invite note for the owner to send. It also rebuilds audience segments from the LinkedIn data export (Connections.csv). Use for "/connect", "/segments", "who should I connect with", "write an invite note", "build my audience segments", "update segments from my export".
---

# Connections

Two jobs: **(A)** weekly career-progression connection suggestions with invite notes, and **(B)** audience segments built from the owner's own LinkedIn data export. **The owner sends every invitation on LinkedIn.** There is no public API for invitations, and this skill never scripts the website. Always with a personal note, and at most 15 a week.

## Trigger
- **A:** `/connect`, "who should I connect with?", or the Daily Run on `connections.suggestion_day` (Mon).
- **B:** `/segments`, "rebuild my segments", or a new export in `data/linkedin-export/`.

## Inputs
- `config/profile.md` (career goal, voice), `config/preferences.yaml` (`limits.connection_requests_per_week`, `connections.*`, `jobs.*`).
- The LinkedIn data export (git-ignored, refreshed monthly; LinkedIn → Settings → Data privacy → Get a copy of your data):
  - `data/linkedin-export/Connections.csv`: existing 1st-degree connections;
  - `data/linkedin-export/Invitations.csv`: sent and received invitations, if the export includes it.
- `data/connections-pipeline.csv` (warm leads from **engagement**), `data/jobs.csv` (target companies).
- People the owner names or pastes (e.g. a speaker list, a recruiter's message, someone from an event).
- This week's logs (invite count).

## Tools used
- `scripts/build_segments.py` in this skill's folder (stdlib Python 3.9+) for job B.
- Web search for public information about a person's or company's work (talks, articles, announcements), to find a real reason to connect. Never fetch or scrape LinkedIn profile pages.
- None on LinkedIn.

## Needs approval
| Action | Who does it | Limit |
|--------|-------------|-------|
| Send a connection invitation | **Owner**, on LinkedIn, pasting the approved note | `limits.connection_requests_per_week` (15), **always with a note** |

**Counting:** count this week's (Mon–Sun) `| connections | invite |` log lines ending `| executed` (logged when the owner confirms sending), plus pipeline rows set to `invited` this week. Use whichever is higher. If neither can be read, treat the allowance as used up. Propose no more than the remaining allowance, even if more people qualify.

## Procedure

### A. Weekly suggestions (CLAUDE.md §7.7)
1. **Gather candidates** from:
   - `data/connections-pipeline.csv` rows at `status = new` (commenters and authors flagged by **engagement**);
   - authors of posts the owner shared or saved to `content/swipe-file/`;
   - people at companies in `data/jobs.csv` with status `shortlisted`, `tailored` or `applied`, *only* where the owner named them or they appear in public material found by web search (talks, articles, press);
   - anyone the owner names this week.
2. **Exclude** anyone in `Connections.csv` (match on profile URL, then on full name + company), anyone with a sent invitation in `Invitations.csv` or at pipeline status `invited` in the last 90 days, and anyone on the never-mention list.
3. **Bucket** each candidate:
   | Bucket | Who | Target share |
   |--------|-----|--------------|
   | Hiring power | Heads of Architecture, CTOs, Chief Data/AI Officers at target banks and FinTechs | 3 |
   | Peers & allies | Senior architects and AI leads one step ahead | 3 |
   | Talent partners | Recruiters for architecture/AI in financial services | 2 |
   | Amplifiers | Creators/practitioners whose audiences overlap the target segments | 2 |
4. **Rank** by strength of the real reason (they engaged with the owner > shared topic this week > target company), then pick `connections.weekly_suggestions` (10), keeping roughly to the bucket shares.
5. **Write an invite note** for each: ≤ 300 characters (count them), referring to the real reason, no pitch, no request for a job, a referral or a call. Templates are in `references/invite-notes.md`. No two notes may share a sentence.
6. **Present** a numbered table: name · role · company · bucket · why now · note (chars), with the profile URL if the owner supplied one. The owner approves, edits or skips each.
7. **The owner sends** the approved invitations on LinkedIn. When they confirm, log `| connections | invite | <first name, bucket> | executed` and set the pipeline row's `status = invited` with today's date.
8. **Follow through:** after each monthly export refresh, check `Connections.csv` for people now connected. Set their pipeline row to `connected` and ask **messaging** for a post-accept opener (the owner sends it). Invitations still pending after 30 days → `ignored`.

### B. Audience segments (CLAUDE.md §8)
1. Check that `data/linkedin-export/Connections.csv` exists. If not, give the owner the download steps and stop.
2. Run, from the workspace root:
   ```bash
   python3 <this skill's folder>/scripts/build_segments.py \
     --input data/linkedin-export/Connections.csv \
     --output audiences/segments.md
   ```
   The script skips LinkedIn's preamble lines and classifies **function**, **seniority** and **sector** with keyword rules. It writes **aggregates only** to `audiences/segments.md`: segment sizes and shares, frequent titles (≥ 2 people), sector mix, frequent companies (≥ 3 people), and connection growth by year. It never writes names, emails or URLs.
3. Read the result. Check the **"Unclassified"** share; if it is above 20%, look at the uncommon titles locally (do not write them to the repo) and propose keyword additions to the script for the owner to approve.
4. Review each segment's **pains, goals, vocabulary, what they engage with and pillars**. The script fills sensible defaults; refine them with evidence from analytics exports and comments, and mark what you changed.
5. Tell the owner the top 3 changes since the last build (segment shifts) and what they mean for the next campaign.

## Outputs
- Approval table in chat; `data/connections-pipeline.csv` statuses (`new → invited → connected / ignored`).
- `audiences/segments.md` (committed, aggregates only).
- `logs/YYYY-MM-DD.md`: lines `HH:MM | connections | invite | <first name, bucket> | prepared|executed|skipped`.

## Guardrails
- CLAUDE.md §2.1, §2.3, §2.7 and §2.8: approval first, the owner sends, no scraping or scripting of LinkedIn, at most 15 a week with a note, and individual rows never leave `data/`.
- Never use scraped lists, purchased data or the owner's contacts' emails for outreach.
- Never suggest someone the owner has marked as never-mention, or a current client contact, unless the owner explicitly asks.
