---
summary: "SQLite tables and the append-only record files in data/."
---

# Database and record files

**Up:** [architecture](README.md) · Code: `services/core/sgpools/db.py`

## `data/sgpools.db`

| Table | One row per | Notes |
| --- | --- | --- |
| `toto_draws` | TOTO draw | numbers, additional, Group 1 prize. From draw 2995 (9 Oct 2014), the first 6/49 draw |
| `toto_prizes` | draw and prize group | share amount and number of winning shares |
| `fourd_draws` | 4D draw | top three prizes. From draw 1419 (1 Jan 2000) |
| `fourd_numbers` | winning 4D number | long format: first, second, third, starter, consolation; 23 per draw |
| `toto_next_draw` | change on the next-draw page | date and estimated Group 1 prize. Until 1 Jan 2027, one row per run |
| `picks` | pick | game, draw date, method (`lens`), numbers, reason, and the result once scored |
| `result_alerts` | results alert sent | one per draw date, so an alert is never repeated |
| `problem_alerts` | problem and day | so each problem is sent once a day |
| `alerts_sent` | | history of the retired pre-draw alert |

```bash
sqlite3 data/sgpools.db "SELECT draw_date, n1,n2,n3,n4,n5,n6, additional FROM toto_draws ORDER BY draw_no DESC LIMIT 5"
```

## Record files

| File | What | Rule |
| --- | --- | --- |
| `data/verdicts.jsonl` | every verdict and correction | **append-only**, checked against the last commit |
| `data/pick_seals.jsonl` | every pick seal | **append-only**, checked against the last commit |
| `data/seals/` | sealed texts and their timestamp proofs | a proof file grows when its Bitcoin block is found |
| `data/calibration.json` | false-alarm rates and detectable bias | rewritten each build |
| `data/test_history.json` | the verdict tests at the end of each of the last 24 months | cache, rebuilt when draws or tests change |
| `data/rl/` | training logs | git-ignored; the RL pages keep their last results without them |
