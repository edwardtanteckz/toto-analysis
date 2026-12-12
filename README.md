# toto-analysis

Exploratory analysis of Singapore Pools **TOTO** (6/49) and **4D** results:

- Scrapes public results from singaporepools.com.sg into SQLite (`data/sgpools.db`).
- A **9:30am and 10pm SGT** job on **GitHub Actions** (`.github/workflows/daily.yml`): fetches new draws,
  rebuilds the report, commits the DB + report back to the repo, publishes the report to GitHub Pages, and sends
  a **Telegram (and/or Slack) results alert at 10pm after every TOTO and 4D draw** (`results_alert.py`):
  the draw's result first (TOTO numbers + how many each pick matched; 4D 1st/2nd/3rd, whether any pick hit any of
  the 23 prize numbers, and a link to the full results), then the next TOTO draw date, its estimated Group 1 prize,
  and the picks for the next TOTO and 4D draws.
- **Pre-draw picks**: 5 TOTO sets and 5 4D numbers for every draw, generated once per draw, then scored against the result:
  - TOTO: *Anti-popular* (avoids numbers other players favour, estimated from Singapore Pools winning-share
    counts, so a win is shared with fewer people), *Typical profile*, *Bayesian posterior*, *Most common*
    (the 6 most-drawn numbers since 6/49 began), *Posterior mean* (highest posterior-mean numbers; with a
    flat prior this usually equals *Most common*).
  - 4D: *Most common pattern*, *Bayesian digit posterior*, *Pure random*, *Most common* (the number that has
    won most often since 2000, across all 23 prizes), *Posterior mean* (each position's highest-posterior-mean digit).
  - The odds are identical for every set: TOTO jackpot 1 in 13,983,816, 4D any prize 1 in 435 (Big bet).

## The report

`reports/eda.html` is one self-contained file with dependency-free **WebGL** charts (`web/charts.js`).
The top bar switches game (TOTO / 4D) and opens on whichever draws next; the left rail switches section:

| Section | Contents |
|---|---|
| **Picks & Results** | Picks for the next draw, the last draw vs the picks (with a link to the official result), recent draws (4D: top 3 prizes) |
| **Pick analysis** | *How lucky are the picks?* Prizes won vs expected, luck percentile, performance by method, matched numbers vs the exact expected distribution (4D: closest near-miss across all 23 winners), running profit/loss per lens at $1 a set, every pick vs its draw. TOTO also shows the estimated popularity of each number with players |
| **EDA** | “Is it random?” Number/digit frequency with Monte Carlo bands, a period heatmap and top-3 table, Bayesian Dirichlet–multinomial posteriors with Bayes factors, randomness tests (chi-square, runs, KS on sums, lag-1 serial correlation, gap test, pair co-occurrence, 4D digit/pattern/repeat tests) with Benjamini–Hochberg correction, and their null distributions |

The EDA **filter** applies to every analysis on the tab: **Current year**, **All data**, or **Current month**
(that month in every year). "Current" is the build date in Singapore time. Each scope is analysed separately
against 10,000 simulated fair histories of the same length. The period heatmap and top-3 table follow the filter:
year by year (all data), month by month (current year), or the current month year by year. A scope with fewer than
12 draws (early January) is disabled. The view is kept in the URL, e.g. `eda.html#4d/eda/month`.

> Lottery draws are independent and designed to be uniform. This project measures how consistent the
> history is with fairness. It does **not** predict numbers.

## Setup

```bash
pip install -r requirements.txt
python update_db.py --backfill-years 2     # first load (~10 min, 1 request/sec)
python update_db.py --toto-history --fourd-history   # TOTO since 6/49 began (Oct 2014), 4D since Jan 2000 (~1.5 h; resumable)
python eda_report.py --open                # build + open reports/eda.html (~1 min; --sims 300 for a quick preview)
cp .env.example .env && chmod 600 .env     # local runs only: Telegram and/or Slack settings
python make_picks.py --show                # picks for the next TOTO and 4D draws
python -m sgpools.notify --test           # send a test message now
python results_alert.py --latest --dry-run  # preview the post-draw results alert for the latest draw
```

## Files

| Path | Purpose |
|---|---|
| `sgpools/scraper.py` | Draw lists, TOTO/4D result pages, next-draw jackpot estimate |
| `sgpools/db.py` | SQLite schema + idempotent inserts |
| `sgpools/notify.py` | Telegram + Slack sender; `python -m sgpools.notify --test` / `--chat-id` |
| `update_db.py` | Backfill / incremental update |
| `analysis/picks.py`, `make_picks.py` | Pre-draw picks, popularity model, scoring past picks |
| `analysis/stats.py` | Monte Carlo, Dirichlet–multinomial, randomness tests, period breakdowns |
| `results_alert.py` | 10pm post-draw results + pick hits for TOTO and 4D, then the upcoming draws (deduped via `result_alerts`) |
| `run_daily.py` | Scheduled entrypoint: update → score/generate picks → rebuild report → alert; sends errors as a notification |
| `eda_report.py`, `web/` | Report builder (runs the analysis per filter scope); page template, app logic and WebGL charts |
| `rl/`, `train_rl.py` | Deep RL agent: draw-by-draw environment with real payouts, PPO policy network, Population Based Training |
| `rl_report.py`, `web/rl_template.html`, `web/rl.js` | Builds `reports/rl.html` (training results + model explanation) from `data/rl/*.json` |
| `.github/workflows/daily.yml` | GitHub Actions schedule, manual run modes, GitHub Pages deploy |

## Deep RL agent

A separate page (`reports/rl.html`, linked from the report's left rail) shows a deep reinforcement-learning agent
trained on past draws. Each draw is one decision: the agent sees history features, buys a ticket, and is paid that
ticket's real payout. It learns with PPO, and 8 agents train at once under Population Based Training, which
fine-tunes every hyperparameter during training. Train = up to 2022, validation (PBT fitness) = 2023-2024,
test = 2025 onwards, used once at the end. Because draws are random, expect it to match a random ticket, not beat it.

```bash
pip install -r requirements-rl.txt          # adds torch (CUDA build recommended)
python train_rl.py --game toto --hours 6    # writes data/rl/toto.json; best weights to models/ (git-ignored)
python train_rl.py --game fourd --hours 6
python rl_report.py --open                  # works mid-run too
```

## Database tables

`toto_draws`, `toto_prizes`, `fourd_draws`, `fourd_numbers` (long format: first/second/third/starter/consolation;
4D history from Jan 2000 with all 23 numbers per draw; TOTO history from draw 2995 on 9 Oct 2014, the first 6/49 draw),
`toto_next_draw` (jackpot estimate snapshots), `picks` (picks per draw + scored result), `result_alerts` (alerts sent).
`alerts_sent` holds the history of the retired pre-draw TOTO alert.

```bash
sqlite3 data/sgpools.db "SELECT draw_date, n1,n2,n3,n4,n5,n6, additional, group1_prize FROM toto_draws ORDER BY draw_no DESC LIMIT 5"
```

## Scheduling (GitHub Actions)

The workflow runs daily at 09:23 and 22:07 Singapore, with backup runs at 10:47 and 23:41 (GitHub sometimes delays or skips scheduled runs). All are safe to run: each alert is recorded once sent. A draw's results alert is never sent before 10pm, even when GitHub starts a delayed morning run in the evening (this happens: morning runs have started as late as 8pm); one missed at night goes out with the next morning's run.
After each run it commits `data/sgpools.db` and `reports/eda.html` back to `main`, so **`git pull` before
looking at the report or running anything locally**. The published page is
**https://edwardtanteckz.github.io/toto-analysis/** (GitHub Pages, updated by every scheduled or manual `daily` run
and linked from the alerts).

Secrets (repo **Settings → Secrets and variables → Actions**): `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`,
optional `SLACK_WEBHOOK_URL`.

Manual runs: **Actions → Daily TOTO/4D job → Run workflow**, mode `test-notification`,
`test-results-alert` (sends the latest draw's results alert now), `dry-run-results-alert` or `daily`.
Or from a terminal: `gh workflow run daily.yml -f mode=test-notification`.
