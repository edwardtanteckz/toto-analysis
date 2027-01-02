"""Fetch Singapore Pools TOTO and 4D results into SQLite.

    python -m jobs.update_db --backfill-years 2   # first load
    python -m jobs.update_db                      # incremental: only draws not yet in the DB
    python -m jobs.update_db --toto-history --fourd-history   # 4D since 2000 (all 23 numbers), TOTO since 6/49 began (Oct 2014)
"""
from __future__ import annotations

import argparse
import logging
from datetime import date, timedelta

from sgpools import db, scraper

log = logging.getLogger("update_db")

GAMES = {
    "toto": ("TOTO", scraper.toto_draw_list, "toto_draws", scraper.fetch_toto, db.insert_toto),
    "fourd": ("4D", scraper.fourd_draw_list, "fourd_draws", scraper.fetch_fourd, db.insert_fourd),
}


def _sync(conn, game: str, refs, table: str, fetch, insert, since: date | None) -> tuple[int, list[str]]:
    """Store the listed draws we don't have. Returns how many, and the past draws that could not be read."""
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
    added, problems = 0, []
    for i, ref in enumerate(todo, 1):
        try:
            result = fetch(ref)
            if not scraper.complete(result):  # a stored draw is never fetched again
                raise ValueError("the result page is not complete")
            insert(conn, result)
            added += 1
            if i % 25 == 0 or i == len(todo):
                log.info("%s: %d/%d (draw %d, %s)", game, i, len(todo), ref.draw_no, ref.draw_date)
        except Exception as e:  # keep going; one bad page shouldn't stop the run
            if ref.draw_date < date.today():
                log.error("%s draw %d failed: %s", game, ref.draw_no, e)
                problems.append(f"{game} draw {ref.draw_no} ({ref.draw_date:%d %b %Y}) is listed but could not be read: {e}")
            else:  # normal on draw night: the official site holds its result pages back for a while
                log.info("%s draw %d is not ready yet: %s", game, ref.draw_no, e)
    return added, problems


def update(backfill_years: float | None = None) -> tuple[dict[str, int], list[str]]:
    """Fetch new draws. Returns the number added per game, and the problems met."""
    since = date.today() - timedelta(days=round(365.25 * backfill_years)) if backfill_years else None
    added, problems = {}, []
    with db.session() as conn:
        for game, (label, draw_list, table, fetch, insert) in GAMES.items():
            try:
                added[game], unread = _sync(conn, label, draw_list(), table, fetch, insert, since)
                problems += unread
            except Exception as e:      # the other game can still be updated
                log.exception("%s update failed", label)
                added[game] = 0
                problems.append(f"{label} results could not be updated: {e}")
    log.info("added: %s", added)
    return added, problems


# Where history starts for each game. Older pages exist (4D back to 1986, TOTO to the 1990s), but:
# - 4D: the early draws have irregular starter counts, so history starts in 2000;
# - TOTO: before draw 2995 it was 6/45 with 6 prize groups, so only the current 6/49 format is loaded.
HISTORY_FROM = {"toto": 2995, "fourd": 1419}  # TOTO 9 Oct 2014 (first 6/49 draw), 4D 1 Jan 2000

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
                result = fetch(ref)
                if ref.draw_no in listed and not scraper.complete(result):
                    raise ValueError("the result page is not complete")
                insert(conn, result)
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
