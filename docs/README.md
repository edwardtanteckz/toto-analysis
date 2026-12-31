---
summary: "Start here: how the docs are organised and where to find what you need."
---

# Toto Analyzer docs

Toto Analyzer checks whether the Singapore Pools TOTO (6/49) and 4D draws look fair, publishes one dated verdict per
game, makes and seals picks before each draw, and sends the results by Telegram or Slack.

Every folder has a `README.md` index with a table of its files. Start here, pick a folder, then follow its index.

| Folder | What is in it |
| --- | --- |
| [architecture/](architecture/README.md) | How it fits together: overview, code layout and the core/web boundary, the daily job, database tables |
| [modules/core/](modules/core/README.md) | Backend: data, picks and seals, the results alert |
| [modules/web/](modules/web/README.md) | The site: one doc per page group, and the data files |
| [methods/](methods/README.md) | The statistics: the verdict rule, how reliable it is, deep tests, winner counts, picks, the RL agent |
| [design/](design/README.md) | Colours, type, chart rules, light and dark themes |
| [process/](process/README.md) | How work is done: setup, operations, development process, decisions |

Outside `docs/`: the root [CLAUDE.md](../CLAUDE.md) (repo map and the rules that are easy to break) and one `CLAUDE.md`
per service ([services/core](../services/core/CLAUDE.md), [services/web](../services/web/CLAUDE.md)). Readers of the site
get the public version of the methods on its own page, [Methods and limits](https://edwardtanteckz.github.io/toto-analysis/methods.html).

## I need to…

| I need to… | Read |
| --- | --- |
| understand what it does and how it fits together | [architecture/system-overview.md](architecture/system-overview.md) |
| know where code goes, or what web may import from core | [architecture/code-layout.md](architecture/code-layout.md) |
| change a page | its doc in [modules/web/](modules/web/README.md), then [design/design-system.md](design/design-system.md) |
| know how the verdict is reached, or change a test | [methods/verdict-rule.md](methods/verdict-rule.md) |
| know what the picks are, and how they are proved | [methods/picks.md](methods/picks.md), [modules/core/picks-and-seals.md](modules/core/picks-and-seals.md) |
| use the data in another program | [modules/web/data-files.md](modules/web/data-files.md) |
| look up a table | [architecture/database.md](architecture/database.md) |
| run it on a new computer | [process/local-setup.md](process/local-setup.md) |
| fix a missed run, a failed check or a wrong verdict | [process/operations.md](process/operations.md) |
| train the RL agent | [methods/rl-agent.md](methods/rl-agent.md) |
| add or move a doc | [process/documentation.md](process/documentation.md) |

## Conventions

- Each doc starts with YAML front matter with a one-line `summary`. Search them with `grep -r '^summary:' docs`.
- One rule has one owner. Other docs link to it rather than repeat it.
- Docs change in the same commit as the behaviour they describe ([process/documentation.md](process/documentation.md)).
- Dates are absolute (2026-12-31), times Singapore time (SGT, UTC+8) unless marked.
