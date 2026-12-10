---
name: connections
description: Grows the owner's network for career progression. Each week it proposes 10 people across hiring power, peers, talent partners and amplifiers, each with a reason and a personal invite note, and sends requests only after approval. Also rebuilds audience segments from the LinkedIn Connections.csv export. Use for "/connect", "/segments", "who should I connect with", "build my audience segments", "update segments from my export".
---

# Connections

Two jobs: **(A)** weekly career-progression connection suggestions with invite notes, and **(B)** audience segments built from the owner's own connection export. Connection requests go out only after the owner approves them, always with a personal note, and at most 15 a week.

## Trigger
- **A:** `/connect`, "who should I connect with?", or the Daily Run on `connections.suggestion_day` (Mon).
- **B:** `/segments`, "rebuild my segments", or a new export in `data/linkedin-export/`.

## Inputs
- `config/profile.md` (career goal, voice), `config/preferences.yaml` (`limits.connection_requests_per_week`, `connections.*`, `jobs.*`).
- `data/linkedin-export/Connections.csv` (git-ignored; the owner downloads it from LinkedIn → Settings → Data privacy → Get a copy of your data).
- `data/connections-pipeline.csv` (warm leads from **engagement**), `data/jobs.csv` (target companies).
- This week's logs (invite count).

## Tools used
- Taplio read tools: `find_comments_to_reply` (people engaging with the owner), `search_inspiration` (authors in the niche), `get_post`, `list_connection_requests`, `get_connection_request`.
- Taplio write tool: `send_connection_request` (approval needed).
- `scripts/build_segments.py` in this skill's folder (stdlib Python 3.9+) for job B.
- If Taplio is unavailable, say so in one line; suggestions can still be built from the pipeline and jobs files, and the owner can send invites by hand.

## Needs approval
| Action | Tool | Limit |
|--------|------|-------|
| Send a connection request | `send_connection_request` | `limits.connection_requests_per_week` (15), **always with a note** |

**Counting (Taplio first):** count invites sent this week (Mon–Sun) with `list_connection_requests`, which is the source of truth and works without local logs. Cross-check with `| connections | invite |` log lines ending `| executed`. If neither can be read, treat the allowance as used up. Propose no more than the remaining allowance, even if more people qualify. Run `get_me` once per session before any write-action and check it matches `config/profile.md`.

## Procedure

### A. Weekly suggestions (CLAUDE.md §7.7)
1. **Gather candidates** from:
   - commenters on the owner's posts (`find_comments_to_reply`);
   - authors found via `search_inspiration` on the pillars;
   - `data/connections-pipeline.csv` rows at `status = new`;
   - people at companies in `data/jobs.csv` with status `shortlisted`, `tailored` or `applied`, *only* where they have appeared in a Taplio result or the owner named them. Never search LinkedIn for employees.
2. **Exclude** anyone already in `Connections.csv` (match on profile URL, then on full name + company), anyone with a pending request (`list_connection_requests`), and anyone invited in the last 90 days.
3. **Bucket** each candidate:
   | Bucket | Who | Target share |
   |--------|-----|--------------|
   | Hiring power | Heads of Architecture, CTOs, Chief Data/AI Officers at target banks and FinTechs | 3 |
   | Peers & allies | Senior architects and AI leads one step ahead | 3 |
   | Talent partners | Recruiters for architecture/AI in financial services | 2 |
   | Amplifiers | Creators/practitioners whose audiences overlap the target segments | 2 |
4. **Rank** by strength of the real reason (they engaged with the owner > shared topic this week > target company), then pick `connections.weekly_suggestions` (10), keeping roughly to the bucket shares.
5. **Write an invite note** for each: ≤ 300 characters (count them), referring to the real reason, no pitch, no request for a job, a referral or a call. Templates are in `references/invite-notes.md`. No two notes may share a sentence.
6. **Present** a numbered table: name · role · company · bucket · why now · note (chars). The owner approves all, some, or edits notes.
7. **Execute** `send_connection_request` with the note for each approved person. Log it, and set the pipeline row's `status = invited`.
8. **Follow through:** in later runs, check `get_connection_request` / `list_connection_requests`. When a request is accepted, set the pipeline row to `connected` and ask **messaging** for a post-accept opener (the owner sends it).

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
4. Review each segment's **pains, goals, vocabulary, what they engage with and pillars**. The script fills sensible defaults; refine them with evidence from analytics and comments, and mark what you changed.
5. Tell the owner the top 3 changes since the last build (segment shifts) and what they mean for the next campaign.

## Outputs
- Approval table in chat; `data/connections-pipeline.csv` statuses (`new → invited → connected / ignored`).
- `audiences/segments.md` (committed, aggregates only).
- `logs/YYYY-MM-DD.md`: lines `HH:MM | connections | invite | <first name, bucket> | prepared|executed|skipped`.

## Guardrails
- CLAUDE.md §2.1, §2.3, §2.7 and §2.8: approval first, Taplio only, at most 15 a week with a note, and individual rows never leave `data/`.
- Never use scraped lists, purchased data or the owner's contacts' emails for outreach.
- Never connect with someone the owner has marked as never-mention, or with a current client contact, unless the owner explicitly asks.
