---
summary: "Index of the site docs: page groups, data files, and how a page is built."
---

# Web modules

**Up:** [modules](../README.md) · Code: `services/web/website` · Rules: [services/web/CLAUDE.md](../../../services/web/CLAUDE.md)

| Doc | Pages | Code |
| --- | --- | --- |
| [fairness.md](fairness.md) | `index.html`, `verdict.html` | `trust.py`, `static/static_template.html` |
| [deep-tests.md](deep-tests.md) | `deep.html` | `deep.py`, `static/deep_template.html`, `static/deep.js` |
| [draw-explorer.md](draw-explorer.md) | `eda.html` | `analyzer.py`, `static/template.html`, `static/app.js` |
| [picks-and-ledger.md](picks-and-ledger.md) | `picks.html`, `luck.html` | the same, plus `static/seals.js` |
| [rl-agent.md](rl-agent.md) | `rl-results.html`, `rl-model.html` | `rl_pages.py`, `static/rl_template.html`, `static/rl.js` |
| [odds-and-methods.md](odds-and-methods.md) | `odds.html`, `methods.html` | `trust.py` |
| [data-files.md](data-files.md) | `api/*.json`, `api/verdict-changes.xml` | `feeds.py` |

## How a page is built

`python -m website.build` asks core for the results, then each page module fills a template through `shell.py`:

- `shell.PAGES` is the list of pages, names and header sections. Add a page there and it appears in the header.
- `shell.render()` puts the shared CSS, header, footer, TOTO/4D switch, chart library and page script into one file. The
  data goes in last, so nothing in it can be taken for a placeholder.
- `shell.only_page()` lets several pages share a template: a section with `data-panel="…/<page>"` or a
  `<!--only:<page>-->` block stays only on its page.
- A page gets only the data it shows. The draw explorer alone carries the full history.
- The game travels in the address (`#toto`, `#4d`), so links open the right one.

`services/web/tests/test_pages.py` checks every built page: nothing unfilled, no outside scripts, every link and anchor works.
