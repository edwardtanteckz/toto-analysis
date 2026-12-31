---
summary: "The home page and the verdict history: what each part shows and where it comes from."
---

# Fairness pages

**Up:** [web modules](README.md) · Code: `trust.py` · The rule: [methods/verdict-rule.md](../../methods/verdict-rule.md)

## Fairness monitor (`index.html`)

- **Headline**: one line over both games. It never says the draws are proven fair.
- **One card per game**: state, number of draws, the closest test, the next draw.
- **Two years of every test**: one bar per month, the test re-run on all draws up to that month's end. Taller is more
  unusual (height follows −log10 p). The dashed line is where a single test would be flagged. The last bar is today's
  verdict. Pointing at a bar reads it out, and the same figures are in a table under each game.
- **What these tests can catch**: the smallest planted flaw caught in 8 of 10 simulations, and the false-alarm rate.
- **Verdict log**: the latest entries.

## Verdict history (`verdict.html`)

- the tests that count, with statistic, p and adjusted p;
- every recorded verdict with its draw range, method version, code version and data hash; a correction sits beside the
  record it fixes;
- how reliable each test is ([methods/reliability.md](../../methods/reliability.md)).
