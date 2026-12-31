---
summary: "The odds page and the public methods page."
---

# Odds and methods

**Up:** [web modules](README.md) · Code: `trust.py`, `services/core/analysis/odds.py`

## Odds and return (`odds.html`)

Odds of every prize and the average return of $1. 4D is exact because its prizes are fixed. TOTO is averaged over all 6/49
draws: when nobody wins Group 1, the whole prize is what a sole winner would have got; when nobody wins Group 2, the median
share stands in.

The 4D Small bet prizes ($3,000, $2,000, $800) are typed in, not read from a page. Check them if Singapore Pools changes its prizes.

## Methods and limits (`methods.html`)

The public account of the method: what the verdict says, data and periods, the tests that count, the flag rule, how picks are
kept, winner counts, data files, known gaps, how to report an error, and the dated method changes. Update it together
with [methods/](../../methods/README.md).
