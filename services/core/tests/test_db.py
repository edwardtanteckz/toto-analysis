"""Inserting is idempotent: the same draw twice changes nothing."""
from __future__ import annotations

from datetime import date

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


def test_the_next_draw_is_stored_only_when_it_changes(tmp_path):
    with db.session(tmp_path / "t.db") as conn:
        for estimate in (1_000_000, 1_000_000, 2_500_000, 1_000_000):
            db.record_next_toto(conn, scraper.NextToto(date(2027, 1, 4), estimate, ""))
        assert [r[0] for r in conn.execute("SELECT est_jackpot FROM toto_next_draw")] == [1_000_000, 2_500_000, 1_000_000]


def test_a_problem_is_new_once_a_day(tmp_path):
    with db.session(tmp_path / "t.db") as conn:
        db.record_reported(conn, ["timeout in <Connection at 0x7f01>"], "2027-01-01")
        again = ["timeout in <Connection at 0x9abc>"]  # the same problem: only the memory address differs
        assert db.unreported(conn, again, "2027-01-01") == []
        assert db.unreported(conn, again, "2027-01-02") == again
