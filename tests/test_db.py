"""Inserting is idempotent: the same draw twice changes nothing."""
from __future__ import annotations

from sgpools import db, scraper


def _dump(conn):
    tables = ("toto_draws", "toto_prizes", "fourd_draws", "fourd_numbers")
    # fetched_at is the insert time, so it is left out of the comparison
    return {t: sorted(tuple(v for k, v in dict(r).items() if k != "fetched_at")
                      for r in conn.execute(f"SELECT * FROM {t}")) for t in tables}


def test_insert_same_draw_twice_changes_nothing(tmp_path, page):
    conn = db.connect(tmp_path / "t.db")
    toto = scraper.parse_toto(page("toto_4247.html"), 4247)
    fourd = scraper.parse_fourd(page("fourd_1419.html"), 1419)  # has a repeated consolation number
    db.insert_toto(conn, toto)
    db.insert_fourd(conn, fourd)
    first = _dump(conn)
    db.insert_toto(conn, toto)
    db.insert_fourd(conn, fourd)
    assert _dump(conn) == first
    assert len(first["toto_draws"]) == 1 and len(first["toto_prizes"]) == 7
    assert len(first["fourd_draws"]) == 1 and len(first["fourd_numbers"]) == 23


def test_stored_values_round_trip(tmp_path, page):
    conn = db.connect(tmp_path / "t.db")
    db.insert_toto(conn, scraper.parse_toto(page("toto_2995.html"), 2995))
    db.insert_fourd(conn, scraper.parse_fourd(page("fourd_5580.html"), 5580))
    t = dict(conn.execute("SELECT * FROM toto_draws").fetchone())
    assert [t[f"n{i}"] for i in range(1, 7)] == [11, 12, 25, 28, 34, 47] and t["additional"] == 15
    assert t["draw_date"] == "2014-10-09"
    f = conn.execute("SELECT number FROM fourd_numbers WHERE category='first'").fetchone()[0]
    assert f == "0361"  # stored as text, leading zero kept
