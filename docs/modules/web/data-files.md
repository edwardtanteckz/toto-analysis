---
summary: "The JSON files and RSS feed at fixed addresses, and the promise behind them."
---

# Data files

**Up:** [web modules](README.md) · Code: `feeds.py`

Published with the pages under <https://edwardtanteckz.github.io/toto-analysis/>:

| Address | Contents |
| --- | --- |
| `api/verdict.json` | the current verdict for both games |
| `api/verdict-history.json` | every recorded verdict and correction, newest first |
| `api/latest-draws.json` | the newest TOTO and 4D results |
| `api/next-picks.json` | picks for the coming draws, with their seals |
| `api/pick-seals.json` | every pick seal; `scripts/verify_picks.py` reads a downloaded copy |
| `api/verdict-changes.xml` | RSS, one item each time a verdict changes |

- Every JSON file starts with `format`, `built_at` and `data_to` (the last draw behind it). Check `data_to` before relying
  on a copy.
- **The addresses stay the same.** Adding a field is fine. Removing one or changing what it means raises `FORMAT`.
- Values come from the same results as the pages, so they can't disagree. `services/web/tests/test_feed.py` checks the published
  files against the records.
