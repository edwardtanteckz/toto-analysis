---
summary: "How often the tests raise a false alarm, the smallest bias they would catch, and the monthly re-runs."
---

# Reliability

**Up:** [methods](README.md) · Code: `services/core/analysis/calibration.py`, `history.py`

## False alarms

Each verdict test runs on simulated fair histories of today's length. A correct 5% test flags about 5% of them, not none, so
the rate must lie within a binomial tolerance of 5%, and the whole verdict must stay within its budget. A quick check runs in
every build; a rate outside its tolerance is reported by the daily job.

## Detectable bias

The same tests run on histories with a planted flaw of growing size. The page shows the smallest size caught 80% of the time.

| Game | Flaw | Size means |
| --- | --- | --- |
| TOTO | one number favoured | how many times as likely as each other number |
| TOTO | a number carried over from the previous draw | in what share of draws |
| 4D | one first digit favoured | how many times as likely |
| 4D | a winning number repeated from the previous draw | in what share of draws |

Anything smaller would probably go unnoticed. The full run (about 20 seconds) happens when the code of the tests changes, or with
`python -m analysis.calibration --full`. Seeds are fixed, so the same code gives the same numbers.

## Monthly history

The bars on the home page: today's tests re-run on all draws up to the end of each of the last 24 months, with 2,000
simulations. Finished months are cached in `data/test_history.json`. They are not past verdicts and never change one.
