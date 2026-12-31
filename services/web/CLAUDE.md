# web (services/web)

Turns core's results into the site: ten self-contained HTML files and the data files. Docs: [docs/modules/web](../../docs/modules/web/README.md),
[design system](../../docs/design/design-system.md).

`website/build.py` (command) → one module per page group (`trust.py`, `analyzer.py`, `deep.py`, `rl_pages.py`, `feeds.py`) → `shell.py` (header,
footer, template filling) → `reports/`.

## Rules

- **Import core only through `toto_core.interface`** (`tests/test_layout.py`). Need more? Add it there and in
  [code-layout.md](../../docs/architecture/code-layout.md).
- No calculations here beyond formatting. Numbers come from core, so every page and data file agrees.
- Pages load nothing from outside. Put scripts and styles in `static/`; the build puts them inside the page.
- Give a page only the data it shows.
- Colours from the tokens in `base.css`, light and dark; charts through `charts.js`, one axis each, with a tooltip and a table.
- Text from data goes through `html.escape`, or `textContent` in JavaScript.
- `reports/deep.html` and `rl-results.html` also store their results: a rebuild reads them back, so don't delete them.
- After a change: `./build_site.sh`, the tests, then look at it in light and dark, at 1280px and 390px, for TOTO and 4D.
