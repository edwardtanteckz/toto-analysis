---
summary: "How results get from Singapore Pools into SQLite, and the checks they must pass before a verdict."
---

# Data pipeline

**Up:** [core modules](README.md) · Code: `sgpools/scraper.py`, `sgpools/db.py`, `jobs/update_db.py`, `analysis/datacheck.py`

## Fetching

- Source: the public result pages of Singapore Pools, one request a second.
- `python -m jobs.update_db` fills in anything missing from the oldest draw held onwards. One bad page does
  not stop the run; it is tried again next time.
- A stored draw is never fetched again, so a page is stored only when it is complete: all seven TOTO prize groups, or all
  23 4D numbers. Right after a draw the numbers can be out before the prize table.
- On draw night an unreadable page is normal and only logged. On special draw nights Singapore Pools sends every result page
  to a temporary one until about 11pm. From the next day, a listed draw that can't be read is reported.
- `--toto-history` loads every 6/49 draw, `--fourd-history` every 4D draw since 2000 (about 1.5 hours together, can be
  stopped and started again). `scripts/run_first_load.sh` does both and builds the site.
- Older draws exist but are left out: before draw 2995 TOTO was 6/45, and early 4D draws have irregular starter counts.

## Data checks

`analysis/datacheck.py` runs on every draw before the verdict. A failure marks that game **Not updated** and sends an
alert naming the rule and the draw.

| Rule | Checks |
| --- | --- |
| `range` | TOTO numbers are 1–49; 4D numbers have 4 digits |
| `repeats` | six different numbers, and an additional number that is not one of them |
| `count` | a 4D draw has 1 + 1 + 1 + 10 + 10 winning numbers |
| `duplicates`, `order`, `gaps` | dates and draw numbers are unique, increasing and complete |
| `age` | the latest draw is recent enough |

## Tests

`tests/test_scraper.py` runs the parsers on saved real pages (`tests/fixtures/`): the latest layout, the first 6/49 draw, a
special draw, 4D from 2000 and 2003, and broken pages. If Singapore Pools changes its pages, save the new one as a fixture first.

Which draw machine or ball set was used is not published (checked 2026-12-31), so it can't be tested.
