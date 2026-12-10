# Job tracker: `data/jobs.csv`

Git-ignored. Create it with exactly this header if it is missing:

```
date_found,company,title,url,source,score,status,next_action,next_action_date,contact
```

| Column | Format | Notes |
|--------|--------|-------|
| date_found | YYYY-MM-DD | Earliest sighting |
| company | text | As written in the posting |
| title | text | As written in the posting |
| url | URL | Canonical job URL, tracking parameters stripped |
| source | `alert-email` / `pasted` / `opened-page` / `recruiter` | |
| score | 0–100 | From the scoring table in SKILL.md |
| status | `new` / `shortlisted` / `tailored` / `applied` / `interview` / `offer` / `rejected` / `withdrawn` | Moves forward only, except to `rejected` / `withdrawn` |
| next_action | short text | e.g. "tailor", "owner to submit", "follow up with recruiter" |
| next_action_date | YYYY-MM-DD | Working days, UK bank holidays excluded |
| contact | text | Recruiter or hiring manager first name + role, if known |

Quote fields that contain commas. Never store salary negotiations, ID numbers or right-to-work documents here.
