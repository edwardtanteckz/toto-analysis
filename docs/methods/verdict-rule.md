---
summary: "The fixed rule behind the verdict: which tests count, how they are adjusted, when a flag becomes evidence."
---

# Verdict rule

**Up:** [methods](README.md) · Code: `services/core/analysis/verdict.py`, `stats.py`

Each game gets one of four verdicts: *No evidence of bias*, *Unusual result, waiting to repeat*, *Evidence of bias*, or
*Not updated: data check failed*. It never says the draws are proven fair.

## The rule (method version 1, 2026-12-31)

1. **Data checks first.** If one fails, the game is *Not updated* ([data pipeline](../modules/core/data-pipeline.md)).
2. **Only these tests count**, on all draws, against 10,000 simulated fair histories or the exact distribution:
   - TOTO (6): number frequency, hottest number, coldest number, carry-over from the previous draw, gaps, sum of six.
   - 4D (5): digits by position, largest digit gap, digit patterns, repeated numbers, order of first prizes.
3. **One false-alarm budget.** 5% in total, half per game, Holm-adjusted within the game. A test is *unusual* when its
   adjusted p is below 0.05.
4. **A flag must repeat.** It becomes *evidence* only if the same test is still flagged after 26 new TOTO draws or 39 new 4D
   draws, about three months. Two runs on nearly the same draws are not independent.

Everything else on the site is exploratory.

## Records

`data/verdicts.jsonl` gets one record per change of data, state or method: draw range, test values, code version, data hash
and the reason. It is append-only.

- A mistake gets a dated correction beside the record: `python -m analysis.verdict correct <id> "<reason>"`.
- `python -m analysis.verdict show` lists the records.

## Changing the rule

Add a dated line to `METHOD_CHANGES`, raise `METHOD_VERSION`, and update this doc and the methods page. Past records keep the
version they were made with. Any edit to `stats.py`, `verdict.py` or `calibration.py` triggers a full recalibration on the next build,
and an edit to `stats.py` also re-runs the monthly history (about three minutes, once).
