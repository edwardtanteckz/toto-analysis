---
summary: "What goes in, what happens to it and what comes out, on one page."
---

# System overview

**Up:** [architecture](README.md) · **Related:** [code layout](code-layout.md) · [jobs and schedule](jobs-and-schedule.md)

```
Singapore Pools result pages
        │  jobs/update_db.py (scraper → data/sgpools.db)
        ▼
  data checks ──► verdict tests ──► verdict rule ──► data/verdicts.jsonl   (one record per change, append-only)
        │
        ├──► picks for the next draw ──► seal ──► data/pick_seals.jsonl    (append-only) ──► OpenTimestamps ──► Bitcoin
        │
        ├──► deep tests, winner counts (exploratory, never change the verdict)
        ▼
  services/web ──► reports/*.html + reports/api/* ──► GitHub Pages
        │
        └──► results alert (Telegram / Slack) at 10pm after each draw
```

- **No server and no build tools.** The site is ten self-contained HTML files plus static data files. Everything a page
  needs is inside it, so it also opens from disk.
- **The repository is the storage.** GitHub Actions runs the job and commits the database, the records and the pages
  back to `main`. That gives every result a public history; `git pull` before working locally.
- **Two services.** `services/core` works things out and keeps the records. `services/web` turns results into pages.
  `scripts/daily_job.py` joins them.
- **What it can't do.** Draws are random: no pick has better odds than another, and the site never says the draws are
  proven fair. See [verdict rule](../methods/verdict-rule.md).
