---
summary: "Set it up on a Mac or Linux computer and build the site."
---

# Local setup

**Up:** [process](README.md)

```bash
git pull                      # the daily job commits to main several times a day
bash setup.sh                 # .venv, packages, import path
./build_site.sh --open        # build every page (about 20 seconds) and open the site
./run_site.sh                 # or serve it at http://127.0.0.1:8070
```

The repository already holds the database, so there is nothing to download. For an empty one: `scripts/run_first_load.sh`.

Alerts from this computer: `cp .env.example .env && chmod 600 .env`, fill it in, then `.venv/bin/python -m sgpools.notify --test`.
`.env` is git-ignored; never commit it.

## Commands

| Command (`.venv/bin/python -m …`) | Does |
| --- | --- |
| `jobs.update_db` | fetch new draws |
| `jobs.make_picks --show` | show the picks for the coming draws, making them if missing |
| `jobs.results_alert --latest --dry-run` | preview the results alert |
| `website.build [--deep]` | build the site, and run the deep tests again |
| `analysis.verdict show` | past verdicts |
| `analysis.seals show` | seals and their timestamps |
| `analysis.winners` | winner counts of the latest draw |
| `pytest -q` | all tests, about ten seconds |

`.venv/bin/python scripts/verify_picks.py` checks the seals.

## Try something without changing anything

```bash
.venv/bin/python -m website.build --sims 300 --out /tmp/preview --no-record    # a quick preview
TOTO_HOME=/tmp/toto-copy .venv/bin/python …                                    # copies of data/, models/ and reports/
```
