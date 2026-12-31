---
summary: "Where code goes: services/core vs services/web, the toto_core.interface boundary, code vs state folders."
---

# Code layout

**Up:** [architecture](README.md) · **Related:** [system overview](system-overview.md)

```
Toto/
├── services/
│   ├── core/                  backend: CLAUDE.md, requirements.txt, requirements-rl.txt
│   │   ├── sgpools/           scraper, database, Telegram/Slack sender
│   │   ├── analysis/          stats, verdict, data checks, calibration, history, picks, seals, winners, odds
│   │   │   ├── run.py         everything the pages show, worked out in one go
│   │   │   ├── parallel.py    runs independent analyses side by side
│   │   │   └── deep/          the six deep tests; run.py runs them all
│   │   ├── rl/                the RL agent: environment, network, training, daily pick
│   │   ├── jobs/              commands: update_db, make_picks, results_alert
│   │   ├── toto_core/         interface.py (all that web may import), paths.py (where files are)
│   │   └── tests/
│   └── web/                   the site: CLAUDE.md
│       ├── website/           build.py (command), shell.py (header, footer), one module per page group, feeds.py
│       │   └── static/        templates, CSS, JavaScript
│       └── tests/             pages, data files, the layout rules, the daily job
├── scripts/                   env.sh, daily_job.py, run_first_load.sh, verify_picks.py
├── docs/                      this documentation
├── setup.sh, build_site.sh, run_site.sh, run_daily.sh
├── .github/workflows/daily.yml
└── data/, models/, reports/   state, committed by the daily job      (.env, logs/, data/rl/, .venv/ are git-ignored)
```

## The boundary rule

- **Web imports core only through `toto_core.interface`.** It offers the results (`fairness`, `deep_tests`,
  `winner_counts`, `training_results`, `problems`), the verdict's rules and words, a few figures the methods page quotes,
  and `REPORTS`.
- **Core never imports web.**
- `services/web/tests/test_layout.py` enforces both and checks that every name web uses exists.
- Web needs something new? Add it to `interface.py` instead of importing `analysis`, `sgpools` or `rl` from web.
- `scripts/daily_job.py` is the one place that uses both services freely.

What this buys: a page can be redesigned without touching the statistics, and `python -m website.build` can rebuild a page
around stored results without running its tests again.

## Code and state

- Code is found from `toto_core.paths.CORE`. State is found from `ROOT`: the repository, or the folder in `TOTO_HOME`.
- `TOTO_HOME=<folder with copies of data/, models/ and reports/>` runs anything without touching the real files.
- `data/`, `models/` and `reports/` stay at the top because the workflow commits them there, and because the append-only checks
  compare a file with the last commit at the same path.

## Import path

`setup.sh` writes `services/core` and `services/web` into the virtual environment (`toto.pth`), so
`.venv/bin/python -m jobs.make_picks --show` works from any folder. The run scripts source `scripts/env.sh`, which sets
`PYTHONPATH`; the workflow sets it for every step; `pytest.ini` sets it for the tests.

## Before 2026-12-31

The commands were scripts in the top folder. Package names did not change.

| Then | Now |
| --- | --- |
| `update_db.py`, `make_picks.py`, `results_alert.py` | `python -m jobs.update_db`, `jobs.make_picks`, `jobs.results_alert` |
| `eda_report.py`, `rl_report.py`, `deep_report.py --restyle` | `python -m website.build` |
| `deep_report.py` | `python -m website.build --deep` |
| `run_daily.py` | `./run_daily.sh` |
| `train_rl.py` | `python -m rl.train` |
| `verify_picks.py` | `scripts/verify_picks.py` |
