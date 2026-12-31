---
summary: "The draw explorer: charts of every draw, filtered by period."
---

# Draw explorer

**Up:** [web modules](README.md) · Code: `analyzer.py`, `static/template.html`, `static/app.js`

- One mark per TOTO number, or per 4D digit and place, against its fair range; picking one shows its details.
- Period tables and heat maps, test results against 10,000 simulated fair histories, Group 1 prizes over time.
- **Filter**: all data, the current year, or the current month across all years. Each choice is a separate analysis
  (`analysis/run.py`). A choice with fewer than 12 draws is turned off, as in early January.
- The address keeps the choice: `eda.html#4d/year`.

Exploratory: only the "all data" tests listed in the [verdict rule](../../methods/verdict-rule.md) count toward the verdict.
