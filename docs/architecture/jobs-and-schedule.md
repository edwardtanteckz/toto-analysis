---
summary: "The daily job step by step, when GitHub runs it, what it commits and what it publishes."
---

# Jobs and schedule

**Up:** [architecture](README.md) · Code: `scripts/daily_job.py`, `.github/workflows/daily.yml` · **Related:** [operations](../process/operations.md)

## Schedule (GitHub Actions)

| SGT | Why |
| --- | --- |
| 09:23 | morning run |
| 13:07 to 22:07, every hour | one of them should start between 10pm and midnight, however late GitHub is |
| 23:41 | last run of the day |

**GitHub starts these runs late.** In December 2026 every run began 4 to 10 hours after its set time, so a single 10pm run
arrived between 2am and 8am. That is why the runs are spread out. A test checks that any delay from 0 to 10 hours still
leaves a run between 10pm and midnight. GitHub can also skip a run, so this is likely, not certain.

Every run is safe to repeat: draws are inserted once, each alert is recorded once sent, and a draw is sealed once. A run
that finds nothing new changes nothing. A results alert is never sent before 10pm on the draw night.

## The daily job

| Step | What | Rebuilds |
| --- | --- | --- |
| Database update | fetch draws not yet stored | |
| Picks | score past picks, make picks for the next draws | |
| Seals | seal new picks, send them for an outside timestamp, follow up earlier ones | |
| Page build | if there are new draws, picks or seals, or the pages miss a stored draw | the seven daily pages and the data files |
| Deep tests | if there are new draws, or the page misses a stored one | `deep.html` |
| Results alert | results, how the picks did, the coming draws | the pages again, if it had to seal picks itself |

One step failing never stops the next, and one game failing to update never stops the other. A page build that failed is
tried again by the next run. All problems go out in one message at the end, and the run is marked failed. The
same problem is sent once a day, however many runs meet it.
The RL pages change only after training ([RL agent](../methods/rl-agent.md)).

## The workflow around it

Runs wait for each other. Each one checks out `main` as it is when it starts, not as it was when GitHub queued it, so it
sees what the run before it saved.

1. **Tests.** If one fails, nothing is updated or published, and an alert is sent.
2. **Daily job** (`./run_daily.sh`).
3. **Check the pick seals** (`scripts/verify_picks.py`). A mismatch stops the save and the publish, and sends an alert.
4. **Save.** Both append-only checks, then a commit of `data/`, `reports/*.html` and `reports/api/` marked `[skip ci]`.
5. **Publish** `reports/` to GitHub Pages.

A push to `main` that changes `reports/*.html` or `reports/api/*` runs steps 1, 3 and 5 only: it publishes and sends no alert.

## Manual runs

**Actions → Daily TOTO/4D job → Run workflow**, or `gh workflow run daily.yml -f mode=<mode>`:

| Mode | Does |
| --- | --- |
| `daily` | the full job |
| `test-notification` | sends a test message |
| `test-results-alert` | sends the latest draw's alert now, not recorded as sent |
| `dry-run-results-alert` | updates the database and prints the alert without sending it |

Secrets (repository settings): `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, optional `SLACK_WEBHOOK_URL`.

## Speed

Analyses that don't depend on each other run in up to four processes (`analysis/parallel.py`). Each seeds its own random
generator, so the results are the same as one after another. `TOTO_WORKERS=1` runs them in one process, for debugging. The
longest single analysis, all TOTO draws with 10,000 simulations, sets the floor: about 15 seconds.
