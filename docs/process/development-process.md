---
summary: "Where a change goes, the checks it needs, and the git rules."
---

# Development process

**Up:** [process](README.md)

| Change | Where | Check |
| --- | --- | --- |
| a page, a chart, a style | `services/web` | `./build_site.sh`, tests, then look at it as in [design system](../design/design-system.md) |
| a data source or a check | `services/core/sgpools`, `analysis/datacheck.py` | a saved page as a fixture, tests |
| a verdict test or the rule | `services/core/analysis` | a new method version ([verdict rule](../methods/verdict-rule.md)), full calibration |
| an exploratory test | `services/core/analysis/deep` | a planted flaw it can catch |
| something web needs from core | `toto_core/interface.py` | `test_layout.py` ([code layout](../architecture/code-layout.md)) |
| the schedule or publishing | `.github/workflows/daily.yml`, `scripts/daily_job.py` | `test_daily_job.py`, then one manual run |

## Rules that are easy to break

- `data/verdicts.jsonl` and `data/pick_seals.jsonl` are only ever added to.
- The verdict comes from the fixed tests alone. A new test starts as exploratory.
- A refactor must not change a number: build before and after, and compare the data inside the pages.
- `scripts/verify_picks.py` uses only the Python standard library, so anyone can run it.
- The addresses under `api/` stay the same.
- Try risky changes on a copy with `TOTO_HOME`.

## Git

- Branch first; commit and push only when asked. Pushing pages to `main` publishes them.
- The daily job commits to `main` too, so fetch before merging.
- The repository is public: no names, local paths, tokens or chat ids in code, docs or commits.

## Tests

`.venv/bin/python -m pytest -q` runs everything without network access. Tests of core are in `services/core/tests`; tests of the pages, the
layout and the daily job in `services/web/tests`.
