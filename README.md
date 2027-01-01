# Toto Analyzer

Are the Singapore Pools **TOTO** (6/49) and **4D** draws fair? This checks every draw with a fixed set of tests, publishes one dated
verdict per game, makes and seals picks before each draw, and sends the results by Telegram or Slack.

**Site: <https://edwardtanteckz.github.io/toto-analysis/>**

Draws are random. No pick here has better odds than any other, and the site never says the draws are proven fair.

```
services/core   backend: results, tests, verdict, picks and seals, RL agent, alerts
services/web    the site: builds the pages and data files (imports core only via toto_core.interface)
scripts/        the daily job, first load, and the seal checker anyone can run
docs/           architecture · modules (core, web) · methods · design · process
data/ models/ reports/    database, records, trained weights and the built site, committed by the daily job
```

## Quick start

```bash
git pull                     # the daily job commits results several times a day
bash setup.sh                # virtual environment, packages, import path
./build_site.sh --open       # build the site and open it
./run_site.sh                # or serve it at http://127.0.0.1:8070
```

## Check the picks yourself

```bash
python3 scripts/verify_picks.py      # needs only Python; also reads a downloaded api/pick-seals.json
```

## How it runs

GitHub Actions runs `run_daily.sh` in the morning and every hour from 1pm to 11.41pm Singapore time: new results, picks, seals, pages, alert.
It then commits the results and publishes the site.

## Docs

Start at [docs/README.md](docs/README.md). Working with Claude Code: [CLAUDE.md](CLAUDE.md).
