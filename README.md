# toto-analysis

Exploratory analysis of Singapore Pools **TOTO** (6/49) and **4D** results:

- Scrapes public results from singaporepools.com.sg into SQLite (`data/sgpools.db`).
- A **9:30am and 10pm SGT** job on **GitHub Actions** (`.github/workflows/daily.yml`): fetches new draws,
  rebuilds the report, commits the DB + report back to the repo, publishes the report to GitHub Pages, and sends
  a **Telegram (and/or Slack) results alert at 10pm after every TOTO and 4D draw** (`results_alert.py`):
  the draw's result first (TOTO numbers + how many each pick matched; 4D 1st/2nd/3rd, whether any pick hit any of
  the 23 prize numbers, and a link to the full results), then the next TOTO draw date, its estimated Group 1 prize,
  and the picks for the next TOTO and 4D draws.
- **Pre-draw picks**: 5 TOTO sets and 6 4D numbers for every draw, generated once per draw, then scored against the result:
  - TOTO: *Anti-popular* (avoids numbers other players favour, estimated from Singapore Pools winning-share
    counts, so a win is shared with fewer people), *Typical profile*, *Bayesian posterior*, *Most common*
    (the 6 most-drawn numbers since 6/49 began), *RL agent* (the deep RL agent's 6 most likely numbers).
    A former *Posterior mean* lens was dropped: with a flat prior it ranks numbers exactly like raw counts, so it
    always repeated *Most common*.
  - 4D: *Most common pattern*, *Bayesian digit posterior*, *Pure random*, *Most common* (the number that has
    won most often since 2000, across all 23 prizes), *Posterior mean* (each position's highest-posterior-mean digit),
    *RL agent* (the deep RL agent's most likely digit in each position).
  - The odds are identical for every set: TOTO jackpot 1 in 13,983,816, 4D any prize 1 in 435 (Big bet).

## The report

Ten self-contained pages in `reports/` with no network requests; the charts are dependency-free **WebGL** (`web/charts.js`).
The header links five sections (Fairness, Draw explorer, Picks, Odds, Methods); Fairness and Picks have a second row of
pages. Pages about one game have a TOTO / 4D switch that opens on whichever draws next, and the choice travels between
pages in the URL hash, e.g. `luck.html#4d`. Light and dark follow the system, with a button to switch.

| Page | Contents |
|---|---|
| **Fairness monitor** (`index.html`) | The home page. Today's verdict per game, two years of every verdict test as monthly bars against the flag line (see *Monthly test history* below), what the tests can catch, and the latest entries of the verdict log |
| **Next draw and results** (`picks.html`) | Picks for the next draw, the last draw vs the picks (with a link to the official result), recent draws (4D: top 3 prizes). Shows each draw's pick seal and its outside timestamp |
| **Ledger** (`luck.html`) | What $1 on every stored pick would have done: spent, won back and net for both games, running totals against the average result at these odds, and results by method. **Check the picks yourself** recomputes every pick seal in the browser. Then, one game at a time: prizes won vs expected, luck percentile, matched numbers vs the exact expected distribution (4D: closest near-miss across all 23 winners), running total per method, every pick vs its draw. TOTO also shows the estimated popularity of each number with players |
| **Odds and return** (`odds.html`) | Odds per TOTO prize group and 4D prize, typical and average prizes from the data, and the average return per $1 (TOTO about 55¢, 4D Big 65.9¢, Small 58¢): the context for the ledger |
| **Draw explorer** (`eda.html`) | How often each ball (TOTO) or digit and place (4D) was drawn, one mark each, against the range for any one of them and the limits for the most extreme. Pick a mark to read it. Then a period heatmap and top-3 table, Bayesian Dirichlet–multinomial posteriors with Bayes factors, randomness tests (chi-square, runs, KS on sums, lag-1 serial correlation, gap test, pair co-occurrence, 4D digit/pattern/repeat tests) with Benjamini–Hochberg correction, and their null distributions |
| **Deep tests** (`deep.html`) | Six harder looks at the same question, most with a planted-flaw control: NIST SP 800-22 bit tests on an exactly-uniform bitstream built from the draws; lottery-exact tests (all pairs and triples, order statistics, carry-over); an ML distinguisher (can a neural network tell real draws from simulated fair ones on held-out data?); betting agents paid at fair odds (anytime-valid e-values); software-generator forensics (autocorrelation, hidden period, LCG fit, seed replay); Chinese calendar and star features (lunar month, zodiac, 五行, 二十八宿, 值星, 九星) vs the numbers drawn, with an out-of-sample check. One Benjamini–Hochberg correction across every test on the page. Below them, for TOTO, **winner counts** per prize group against the number expected for the tickets sold (tickets, not the draw). Exploratory: never changes the verdict |
| **Verdict history** (`verdict.html`) | The verdict per game, the tests that count (statistic, p, adjusted p, result), the timeline of past verdicts with the reason for each change and any corrections, and how reliable each test is: false-alarm rate on fair data and the smallest planted flaw it catches |
| **Methods and limits** (`methods.html`) | Data source and checks, periods covered, the tests that count, the flag rule, how picks are kept and sealed, the data files, known gaps (no draw machine or ball set data is published), how to report an error, and the dated method changes |
| **RL: Training results** (`rl-results.html`) | The deep RL agent's training: validation return per agent, every hyperparameter as PBT tunes it, fine-tuning events, diagnostics, the held-out test verdict, what the agent learned, best hyperparameters |
| **RL: How the model works** (`rl-model.html`) | Environment, state features, network, ticket sampling, PPO, PBT, the entropy floor, scoring, and every hyperparameter |

The draw explorer's **filter** applies to every analysis on the page: **Current year**, **All data**, or **Current month**
(that month in every year). "Current" is the build date in Singapore time. Each scope is analysed separately
against 10,000 simulated fair histories of the same length. The period heatmap and top-3 table follow the filter:
year by year (all data), month by month (current year), or the current month year by year. A scope with fewer than
12 draws (early January) is disabled. The view is kept in the URL, e.g. `eda.html#4d/month`.

> Lottery draws are independent and designed to be uniform. This project measures how consistent the
> history is with fairness. It does **not** predict numbers.

## Setup

```bash
pip install -r requirements.txt
python update_db.py --backfill-years 2     # first load (~10 min, 1 request/sec)
python update_db.py --toto-history --fourd-history   # TOTO since 6/49 began (Oct 2014), 4D since Jan 2000 (~1.5 h; resumable)
python eda_report.py --open                # build every page except deep and rl-*, and open the site (~1 min; --sims 300 for a quick preview)
python eda_report.py --sims 300 --out /tmp/preview --no-record   # preview elsewhere without touching the verdict history
python -m pytest -q                        # tests (pip install pytest): parsers on saved pages, inserts, data checks, verdict rule
python -m analysis.verdict show            # past verdicts; `correct <id> "<reason>"` adds a correction beside one
python -m analysis.calibration --full      # re-measure false-alarm rates and detectable bias (about 20 s)
cp .env.example .env && chmod 600 .env     # local runs only: Telegram and/or Slack settings
python -m analysis.history                 # fill in the monthly test history (about 3 min the first time, then cached)
python deep_report.py --open               # build deep.html (about 2 min; --quick for a faster preview)
python deep_report.py --restyle && python rl_report.py   # after a design change: rebuild these pages around their current results
python make_picks.py --show                # picks for the next TOTO and 4D draws
python make_picks.py --supersede "reason" --game toto   # replace sealed picks before sales close (the old ones stay on record)
python verify_picks.py                     # recompute every pick seal (needs only Python, no packages)
python -m analysis.seals show              # every seal and the state of its outside timestamp
python -m analysis.winners                 # TOTO winner counts per prize group against expected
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
| `analysis/seals.py`, `verify_picks.py`, `web/seals.js` | Pick seals and outside timestamps; the offline and in-browser checks |
| `analysis/winners.py` | TOTO winner counts per prize group against expected |
| `feeds.py` | Data files in `reports/api/` and the RSS feed |
| `analysis/stats.py` | Monte Carlo, Dirichlet–multinomial, randomness tests, period breakdowns |
| `results_alert.py` | 10pm post-draw results + pick hits for TOTO and 4D, then the upcoming draws (deduped via `result_alerts`) |
| `run_daily.py` | Scheduled entrypoint: update → score/generate picks → rebuild report → alert; sends errors as a notification |
| `eda_report.py`, `web/template.html`, `web/app.js` | Analyzer pages (runs the analysis per filter scope); also records the verdict and builds the fairness pages |
| `analysis/verdict.py`, `analysis/datacheck.py`, `analysis/calibration.py` | Verdict rule and append-only history, data checks, false-alarm rate and detectable bias |
| `trust_pages.py`, `web/static_template.html` | Front-page verdict banner, `verdict.html`, `methods.html`, `odds.html` |
| `tests/`, `tests/fixtures/` | pytest suite; saved real Singapore Pools result pages |
| `analysis/deep/`, `deep_report.py`, `web/deep_template.html`, `web/deep.js` | Deep tests page (see below); rebuilt by the daily job whenever there are new draws |
| `report_pages.py`, `web/nav.html`, `web/games.html`, `web/nav.js`, `web/base.css` | Shared page shell: page list, header, game switch, footer, styles |
| `rl/`, `train_rl.py` | Deep RL agent: draw-by-draw environment with real payouts, PPO policy network, Population Based Training; `rl/infer.py` runs it with numpy for the daily picks |
| `rl_report.py`, `web/rl_template.html`, `web/rl.js` | Builds `rl-results.html` and `rl-model.html` from `data/rl/*.json` |
| `.github/workflows/daily.yml` | GitHub Actions schedule, manual run modes, GitHub Pages deploy |

## Deep tests

`python deep_report.py` builds `reports/deep.html` from six modules in `analysis/deep/`. The bit tests, the distinguisher, the betting
agents and the forensics also run on a deliberately flawed history (a positive control), so a clean result means the test
could have caught a flaw and did not.

| Module | Question | Method |
|---|---|---|
| `bits.py` | Do the results pass the standard battery for random number generators? | Draws become exactly-uniform bits (TOTO: rank of the set among C(49,6), keep ranks below 2^23; 4D: top-3 prizes below 8192), then NIST SP 800-22 tests: monobit, block frequency, runs, longest run, spectral, serial, approximate entropy, cumulative sums, linear complexity, plus compression |
| `exact.py` | Do combinations and carry-over match the exact model? | Chi-square over all 1,176 pairs and 18,424 triples, order-statistic means and covariances, numbers repeated from the previous draw, consecutive numbers; 4D: independence between digit positions, all 10,000 numbers, repeats within and between draws. Nulls from the hypergeometric model or simulated fair histories |
| `distinguisher.py` | Can a neural network tell real draws from fair ones? | Classifier two-sample test: train a small numpy MLP on the first 70% of the real history vs simulations, score AUC on the last 30%, compare with the same procedure on fair histories |
| `betting.py` | Can a learning agent grow money at fair odds? | Six online agents (hot, cold, recent, repeat, avoid, policy-gradient learner) bet before every draw with no house cut. Wealth is a test martingale: reaching $20 rejects fairness at 5%, valid at any stopping time |
| `prng.py` | Do the results look like software? | Ljung-Box autocorrelation, Fisher's g for a hidden period, linear-congruential fit, same-value-same-successor, replaying Python/numpy generators from date, draw-number and draw-time seeds |
| `calendar_cn.py` | Do the numbers depend on the Chinese calendar or the stars? | 11 features per draw date from `lunar_python`, group x number chi-square with a permutation null, and an out-of-sample test of each group's "lucky numbers" |

The page applies one Benjamini-Hochberg correction across all of its tests. `--quick` cuts the simulation counts for a preview.

## Deep RL agent

Two pages (*Training results*, *How the model works*) show a deep reinforcement-learning agent
trained on past draws. Each draw is one decision: the agent sees history features, buys a ticket, and is paid that
ticket's real payout. It learns with PPO, and 8 agents train at once under Population Based Training, which
fine-tunes every hyperparameter during training. Train = up to 2022, validation (PBT fitness) = 2023-2024,
test = 2025 onwards, used once at the end. An entropy floor (90% of the maximum) stops agents collapsing onto a few
tickets that happened to win. Because draws are random, expect it to match a random ticket, not beat it.

The trained weights are exported to `models/rl_<game>.npz` (committed). The daily job runs them with numpy only
(no torch) and adds the agent's pick as the *RL agent* lens, refreshed until the draw if the model changes.

```bash
pip install -r requirements-rl.txt          # adds torch (CUDA build recommended)
python train_rl.py --game toto --hours 6    # writes data/rl/toto.json (git-ignored); best weights to models/*.pt
python train_rl.py --game fourd --hours 6
python -m rl.infer --export                 # models/*.pt -> models/rl_<game>.npz for the daily picks
python rl_report.py --open                  # works mid-run too
```

## Fairness verdict

The home page opens with one plain, dated verdict per game, generated from fixed rules (`analysis/verdict.py`):
*No evidence of bias in N draws up to <date>*, *An unusual result … counts as evidence only if it is still unusual
after K more draws*, *Evidence of bias …*, or *Not updated: data check failed (…)*. It never says "proven fair".

- **One rule for many tests.** Only 6 TOTO tests (frequency chi-square, hottest and coldest number, lag-1 serial
  correlation, gap test, KS on sums) and 5 4D tests (digit chi-square, largest digit deviation, digit patterns, repeats,
  1st-prize runs) count, on all draws. Each game gets half of a 5% false-alarm budget, Holm-adjusted within the game.
  A flag counts as evidence only if it repeats after 26 new TOTO or 39 new 4D draws. Everything else is exploratory.
- **Data checks first** (`analysis/datacheck.py`): number range, repeated numbers, 4D counts, duplicate dates, date
  order, missing draw numbers, latest draw age. A failure marks that game *Not updated* and alerts on Telegram.
- **History** (`data/verdicts.jsonl`): one record per change of data, state or method, with the draw range, test values,
  code version, data hash and the reason for the change. Append-only: the daily job refuses to commit an edited file.
- **Monthly test history** (`analysis/history.py`, `data/test_history.json`): today's tests re-run on all draws up to
  the end of each of the last 24 months, for the bars on the home page. The newest bar is the current verdict's own
  p-value. Finished months are cached and re-run only when their draws or the test code change. These are re-runs, not
  past verdicts, and never change one.
- **False alarms and detectable bias** (`analysis/calibration.py`, `data/calibration.json`): each test on simulated fair
  histories (rate must be within a binomial tolerance of 5%, not zero) and on planted flaws (heavy ball, carry-over,
  favoured 4D digit, repeated 4D number). A quick check runs every build; the full run whenever the test code changes.
- **Tests** (`tests/`): parsers on saved real pages (latest, the first 6/49 draw, a special draw, 4D from 2000 and
  2003, broken and truncated pages), idempotent inserts, data checks, the verdict rule and the calibration. The daily
  workflow runs them first and publishes nothing if they fail.
- **Draw machine and ball set:** not published by Singapore Pools (checked 31 Dec 2026), so not tested; noted on the
  methods page.

## Pick seals

New picks are sealed by the daily job (`analysis/seals.py`): a fixed text with the game, draw date, picks, methods, time
and code version, and its SHA-256, one line per seal in `data/pick_seals.jsonl`. That file is append-only, like the verdicts.

- **Locked.** `picks.ensure()` no longer changes a sealed draw and `--regenerate` refuses. `--supersede "reason"` adds a
  new seal that names the old one, only before 6pm on the day of the draw. A seal made later is marked late. Picks from
  before sealing began are unsealed.
- **Outside timestamp.** Each hash goes to the public OpenTimestamps servers (free, no account). The proof is
  `data/seals/<id>.txt.ots`, next to the sealed text, for `ots verify`. Later runs collect the Bitcoin block and check
  it: *pending*, *confirmed* (block made before sales closed) or *late*. If the servers are down, the job reports it and
  tries again next time; the picks are sealed all the same. The results alert carries the first 16 characters of each hash.
- **Checks.** `verify_picks.py` recomputes every hash and compares the sealed picks with the database. The daily job
  runs it and publishes nothing on a mismatch. The ledger page does the same check in the browser.

## Data files

Written with the pages to `reports/api/` (`feeds.py`) and published at fixed addresses:

| Address under https://edwardtanteckz.github.io/toto-analysis/ | Contents |
|---|---|
| `api/verdict.json` | Current verdict for both games |
| `api/verdict-history.json` | Every recorded verdict and correction |
| `api/latest-draws.json` | Newest TOTO and 4D results |
| `api/next-picks.json` | Picks for the coming draws, with their seals |
| `api/pick-seals.json` | Every pick seal; `python verify_picks.py pick-seals.json` checks a downloaded copy |
| `api/verdict-changes.xml` | RSS: one item per verdict change |

Each JSON file has `format` (raised when a field is removed or changes meaning), `built_at` and `data_to`, the last draw
behind it.

## Winner counts

`analysis/winners.py` compares the winners of each TOTO prize group with the number expected, for the deep tests page.
Sales come from Groups 3 and 4 (5.5% and 3% of a prize pool that is 54% of stakes after GST). Expected counts allow for
popular numbers through a weight per number, fitted to past winner counts, and for the other groups in the same draw.
The normal range is the middle 99% of past draws, each predicted by a fit without it. A planted shortfall is caught 9
times in 10 from about 10% (Group 7) to 45% (Group 3) in one draw. It looks at ticketing, not the draw, and never changes
the verdict. 4D winner counts are not published.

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
Each run first runs the tests (nothing is updated or published if they fail).
After each run it commits `data/sgpools.db`, `data/verdicts.jsonl`, `data/calibration.json`, `data/test_history.json`, `data/pick_seals.jsonl`, `data/seals/`, `reports/*.html` and `reports/api/` back to `main`, so **`git pull` before
looking at the report or running anything locally**. The published page is
**https://edwardtanteckz.github.io/toto-analysis/** (GitHub Pages, updated by every scheduled or manual `daily` run
and linked from the alerts).

Secrets (repo **Settings → Secrets and variables → Actions**): `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`,
optional `SLACK_WEBHOOK_URL`.

Manual runs: **Actions → Daily TOTO/4D job → Run workflow**, mode `test-notification`,
`test-results-alert` (sends the latest draw's results alert now), `dry-run-results-alert` or `daily`.
Or from a terminal: `gh workflow run daily.yml -f mode=test-notification`.
