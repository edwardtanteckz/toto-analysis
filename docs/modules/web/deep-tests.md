---
summary: "The deep tests page: six harder looks and the TOTO winner counts."
---

# Deep tests page

**Up:** [web modules](README.md) · Code: `deep.py`, `static/deep.js` · Methods: [deep tests](../../methods/deep-tests.md), [winner counts](../../methods/winner-counts.md)

- A summary row per section with its lowest adjusted p, then the six sections, one game at a time.
- **Winner counts** (TOTO only) come last and are labelled as separate: they look at ticket sales, not at the draw.
- The page says at the top that nothing on it changes the verdict.

`python -m website.build --deep` runs the tests again. Without `--deep`, the page is rebuilt around the results already in it,
and only the winner counts are worked out again.
