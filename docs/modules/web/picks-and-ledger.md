---
summary: "The picks page and the ledger: coming picks, results, running totals and the seal check."
---

# Picks and ledger

**Up:** [web modules](README.md) · Code: `analyzer.py`, `static/app.js`, `static/seals.js` · **Related:** [picks and seals](../core/picks-and-seals.md)

## Next draw and results (`picks.html`)

The picks for the coming draw with their seal and its timestamp state, the last draw against its picks with a link to the
official result, and the last 15 draws.

## Ledger (`luck.html`)

- What $1 on every stored pick would have done: spent, won back and net, with the average result at these odds.
- **Check the picks yourself**: every sealed text and hash, recomputed in the reader's browser when the page opens. It shows match,
  mismatch or unsealed, and links to the proof file and the script. The page says that checking a page with itself still means trusting
  the page.
- One game at a time: prizes against expected, luck percentile, numbers matched against the exact distribution, and
  every pick against its draw.
- For TOTO, how popular each number is with players.
