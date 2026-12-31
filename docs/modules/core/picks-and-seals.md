---
summary: "When picks are made, how they are sealed and timestamped, and the three ways to check them."
---

# Picks and seals

**Up:** [core modules](README.md) · Code: `analysis/picks.py`, `analysis/seals.py`, `jobs/make_picks.py`, `scripts/verify_picks.py`,
`services/web/website/static/seals.js` · What the methods are: [methods/picks.md](../../methods/picks.md)

## Life of a pick

1. **Made** by the daily job for the next draw of each game, seeded by game and date, and stored in `picks`.
2. **Sealed.** `seals.py` writes a fixed text (game, draw date, picks, methods, time, code version) and its SHA-256: one line in
   `data/pick_seals.jsonl`, and the text in `data/seals/<id>.txt`.
3. **Stamped.** The hash, salted, goes to the public OpenTimestamps servers (free, no account). The proof is
   `data/seals/<id>.txt.ots`. Later runs collect the Bitcoin block and check it: *pending*, *confirmed* (block made before
   sales closed) or *late*. A block's own time can be off by an hour or two.
4. **Announced.** The results alert carries the first 16 characters of each hash.
5. **Scored** after the draw.

Before sealing, the RL agent's pick is refreshed if a new model is exported. After sealing, nothing changes.

## Rules

- `picks.ensure()` refuses to change a sealed draw, and so does `--regenerate`.
- `python -m jobs.make_picks --supersede "reason" [--game toto|fourd]` adds a new seal that names the old one, only before sales
  close (6pm on the day of the draw). Both stay on record.
- A seal made after sales close is marked **late**.
- Picks from before sealing began (2026-12-31) are **unsealed** and shown as such.
- If the timestamp servers are down, the job reports it and tries again next run. The picks are sealed all the same.

## Checking

| Check | Where | On a mismatch |
| --- | --- | --- |
| `python scripts/verify_picks.py` | in the workflow, before anything is saved | nothing is saved or published; an alert is sent |
| the same on a downloaded `pick-seals.json` | on any computer, needs only Python | names the draw and exits with an error |
| `static/seals.js` | the ledger page, in the reader's browser | the row says so |
| `ots verify data/seals/<id>.txt.ots` | the standard OpenTimestamps client | proves the time without this site |
| `python -m analysis.seals check-append-only` | in the workflow | the commit is refused |

`python -m analysis.seals show` lists every seal and its state. The browser and the script must agree:
`tests/test_seals.py` runs both on the same cases.

**What a seal does not prove:** that a pick is any good. Every pick has the same odds.
