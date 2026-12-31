---
summary: "TOTO winners per prize group against the number expected for the tickets sold. About ticketing, not the draw."
---

# Winner counts

**Up:** [methods](README.md) · Code: `services/core/analysis/winners.py`

Does each draw have about as many winners in each prize group as its sales imply? A missing or doubled batch of winners would show
here. It looks at ticketing, not at the draw, so it has no part in the verdict.

1. **Sales.** Groups 3 and 4 share 5.5% and 3% of a prize pool that is 54% of stakes after GST
   ([TOTO game rules](https://www.gra.gov.sg/api/media/29a5030f-b1f3-4441-92cf-f48651458562/toto-game-rules_2mar26.pdf), clauses 5.4, 5.5 and 5.8).
   Winners times share amount gives the pool, and the pool gives the number of sets sold. Both groups give the same pool in every
   draw. The level is fitted, because counts run about 3% above a plain 54% sum, which the GST wording explains.
2. **Popular numbers.** Players favour some numbers, so each number has a weight, fitted to past winner counts, and part of the
   sales are random sets.
3. **Expected count** for a group: exact odds, times sales, times how popular the drawn numbers are, allowing for the other
   groups in the same draw.
4. **Normal range**: the middle 99% of past draws, each predicted by a fit that did not see it.

**What it can catch.** A shortfall is caught 9 times in 10 from about 10% (Group 7), 13% (Group 5), 19% (Group 6), 31% (Group 4) and
45% (Group 3) in one draw; one lasting 26 draws from about 2% to 10%. About 5% of normal draws have at least one group outside its
range, so a single mark means little.

4D winner counts are not published. `python -m analysis.winners` prints the latest draw.
