# Toto Analyzer: project context

Checks whether Singapore Pools TOTO and 4D draws look fair, publishes a dated verdict per game, makes and seals picks before each draw,
and sends results alerts. Python, SQLite, static HTML. GitHub Actions runs it and commits the results; GitHub Pages serves the site.

**Docs: [docs/README.md](docs/README.md).** Read the doc for an area before changing it, and update it in the same commit.

## Repo map

| Path | What |
|---|---|
| `services/core/` | **core** (backend): `sgpools/` data, `analysis/` tests, verdict, picks, seals, `rl/`, `jobs/` commands, `toto_core/interface.py` (all web may import), `toto_core/paths.py`, `tests/`. Rules: [services/core/CLAUDE.md](services/core/CLAUDE.md) |
| `services/web/` | **web** (the site): `website/` page builders, `website/static/` templates, CSS, JS, `tests/`. Rules: [services/web/CLAUDE.md](services/web/CLAUDE.md) |
| `scripts/` | `daily_job.py` (joins both services), `env.sh`, `run_first_load.sh`, `verify_picks.py` (standalone) |
| `setup.sh`, `build_site.sh`, `run_site.sh`, `run_daily.sh` | local setup, build, view, daily job |
| `data/`, `models/`, `reports/` | state, **committed by the daily job**; `TOTO_HOME` points to a copy |
| `.github/workflows/daily.yml` | schedule, checks, save, publish |

## Commands

```bash
.venv/bin/python -m pytest -q                      # all tests, no network
./build_site.sh                                    # all pages; --deep runs the deep tests again
.venv/bin/python -m jobs.results_alert --latest --dry-run
.venv/bin/python scripts/verify_picks.py
TOTO_HOME=<copy> .venv/bin/python -m website.build # try it on a copy of data/, models/, reports/
```

## Rules that are easy to break

- **Public repository:** no names, local paths, tokens or chat ids in code, docs or commits. Never commit or print `.env`.
- **Append-only:** never edit or remove a line of `data/verdicts.jsonl` or `data/pick_seals.jsonl`. Corrections and replacements are added.
- **Never regenerate or edit sealed picks.** Use `jobs.make_picks --supersede "reason"` before sales close.
- **Only the fixed tests make the verdict.** Everything else is exploratory and must say so. Never write "proven fair".
- **Core/web boundary:** web imports core only via `toto_core.interface`; core never imports web (`test_layout.py`).
- **Pushing `reports/` to `main` publishes the site.** Commit, push and merge only when asked; branch first.
- `./run_daily.sh` with a filled `.env` sends real alerts.
- Editing `stats.py`, `verdict.py` or `calibration.py` triggers a full recalibration; `stats.py` also re-runs the monthly history.
- A refactor must not change a number: compare the data inside the pages before and after.
- The addresses under `reports/api/` stay the same; removing a field raises `FORMAT`.
- `git pull` first: the daily job commits to `main` several times a day.
