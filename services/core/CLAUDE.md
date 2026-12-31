# core (services/core)

Works things out and keeps the records. Docs: [docs/modules/core](../../docs/modules/core/README.md), [docs/methods](../../docs/methods/README.md).

| Package | What |
|---|---|
| `sgpools/` | `scraper.py`, `db.py`, `notify.py` |
| `analysis/` | `stats.py` (tests), `verdict.py` (rule, records), `datacheck.py`, `calibration.py`, `history.py`, `picks.py`, `seals.py`, `winners.py`, `odds.py`; `run.py` runs everything the pages show, `deep/` the deep tests, `parallel.py` runs them side by side |
| `rl/` | environment, network, training, `infer.py` (daily pick, numpy only) |
| `jobs/` | commands: `update_db`, `make_picks`, `results_alert` |
| `toto_core/` | `interface.py`, `paths.py` |

## Rules

- **Never import `website`.** What web needs goes into `toto_core/interface.py`; keep it a list of names, with the work elsewhere.
- Files are found through `toto_core.paths` (`CORE` for code, `DATA`, `MODELS`, `REPORTS` for state), never from `__file__`.
- Open the database with `with db.session() as conn:`.
- Every simulation seeds its own generator, so results repeat exactly and jobs can run in any order.
- A function given to `parallel.run` must be importable (no lambdas), and its arguments and result must be plain data.
- A new exploratory test needs a planted flaw it can catch. A change to a verdict test needs a new method version
  ([verdict rule](../../docs/methods/verdict-rule.md)).
- Inserts are idempotent; one bad page never stops a run.
- Torch is only for `rl/train.py` and `rl/agent.py`. The daily job must run without it.
- Tests use no network and never write to the real `data/`.
