#!/usr/bin/env python3
"""Fetch Singapore Pools TOTO and 4D results into SQLite.

    python update_db.py --backfill-years 2   # first load
    python update_db.py                      # incremental: only draws not yet in the DB
    python update_db.py --toto-history --fourd-history   # 4D since 2000 (all 23 numbers), TOTO since 6/49 began (Oct 2014)
"""
from __future__ import annotations

import argparse
import logging
from datetime import date, timedelta

from sgpools import db, scraper

log = logging.getLogger("update_db")


def _sync(conn, game: str, refs, table: str, fetch, insert, since: date | None) -> int:
    have = db.existing_draws(conn, table)
    if since is None:
        # Incremental: fill anything missing from the oldest draw we hold onwards
        # (or the last 2 years if the table is empty).
        row = conn.execute(f"SELECT MIN(draw_date) FROM {table}").fetchone()
        since = date.fromisoformat(row[0]) if row[0] else date.today() - timedelta(days=730)
    todo = sorted(
        (r for r in refs if r.draw_no not in have and r.draw_date >= since and not r.cancelled),
        key=lambda r: r.draw_no,
    )
    added = 0
    for i, ref in enumerate(todo, 1):
        try:
            insert(conn, fetch(ref))
            added += 1
            if i % 25 == 0 or i == len(todo):
                log.info("%s: %d/%d (draw %d, %s)", game, i, len(todo), ref.draw_no, ref.draw_date)
        except Exception as e:  # keep going; one bad page shouldn't stop the run
            log.error("%s draw %d failed: %s", game, ref.draw_no, e)
    return added


def update(backfill_years: float | None = None) -> dict[str, int]:
    since = date.today() - timedelta(days=round(365.25 * backfill_years)) if backfill_years else None
    conn = db.connect()
    try:
        added = {
            "toto": _sync(conn, "TOTO", scraper.toto_draw_list(), "toto_draws", scraper.fetch_toto, db.insert_toto, since),
            "fourd": _sync(conn, "4D", scraper.fourd_draw_list(), "fourd_draws", scraper.fetch_fourd, db.insert_fourd, since),
        }
    finally:
        conn.close()
    log.info("added: %s", added)
    return added


# Where history starts for each game. Older pages exist (4D back to 1986, TOTO to the 1990s), but:
# - 4D: the early draws have irregular starter counts, so history starts in 2000;
# - TOTO: before draw 2995 it was 6/45 with 6 prize groups, so only the current 6/49 format is loaded.
HISTORY_FROM = {"toto": 2995, "fourd": 1419}  # TOTO 9 Oct 2014 (first 6/49 draw), 4D 1 Jan 2000

GAMES = {
    "toto": ("TOTO", scraper.toto_draw_list, "toto_draws", scraper.fetch_toto, db.insert_toto),
    "fourd": ("4D", scraper.fourd_draw_list, "fourd_draws", scraper.fetch_fourd, db.insert_fourd),
}


def history(game: str, from_draw: int | None = None) -> int:
    """Load every draw of `game` from `from_draw` (default: HISTORY_FROM) up to the latest.
    4D draws include all 23 numbers (1st/2nd/3rd, 10 starter, 10 consolation). Only draws not yet
    in the DB are fetched, so it can be stopped and re-run to resume or retry failures."""
    label, draw_list, table, fetch, insert = GAMES[game]
    from_draw = HISTORY_FROM[game] if from_draw is None else from_draw
    conn = db.connect()
    try:
        listed = {r.draw_no: r for r in draw_list()}  # last ~3 years, with cancel flags
        latest = max(listed)
        have = db.existing_draws(conn, table)
        todo = [
            listed.get(n) or scraper.draw_ref(n)
            for n in range(from_draw, latest + 1)
            if n not in have and not (n in listed and listed[n].cancelled)
        ]
        log.info("%s history: %d draws to fetch (draws %d-%d, %d already in DB)", label, len(todo), from_draw, latest, len(have))
        added, failed = 0, []
        for i, ref in enumerate(todo, 1):
            try:
                insert(conn, fetch(ref))
                added += 1
            except Exception as e:  # cancelled/missing draws land here; re-run to retry
                failed.append(ref.draw_no)
                log.error("%s draw %d failed: %s", label, ref.draw_no, e)
            if i % 100 == 0 or i == len(todo):
                log.info("%s history: %d/%d (draw %d), %d failed", label, i, len(todo), ref.draw_no, len(failed))
        if failed:
            log.warning("%s history: %d draws failed: %s", label, len(failed), failed)
        return added
    finally:
        conn.close()


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--backfill-years", type=float, help="load every draw from the last N years")
    for game, label in (("toto", "TOTO"), ("fourd", "4D")):
        p.add_argument(f"--{game}-history", type=int, nargs="?", const=-1, metavar="FROM_DRAW",
                       help=f"load all {label} draws from draw FROM_DRAW (default: #{HISTORY_FROM[game]})")
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    ran = False
    for game in ("toto", "fourd"):
        frm = getattr(args, f"{game}_history")
        if frm is not None:
            log.info("%s added: %d", game, history(game, None if frm == -1 else frm))
            ran = True
    if not ran:
        update(args.backfill_years)


if __name__ == "__main__":
    main()
