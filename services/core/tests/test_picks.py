"""Scoring: a draw whose result page could not be read for a while is still scored once it can."""
from __future__ import annotations

import json
from datetime import date

from analysis import picks
from sgpools import db, scraper


def _draw(no, day, numbers):
    return scraper.TotoResult(no, day, numbers, 49, 1_000_000, [(g, 10, 1) for g in range(1, 8)])


def test_a_late_result_replaces_no_draw(tmp_path):
    with db.session(tmp_path / "t.db") as conn:
        with conn:
            conn.execute("INSERT INTO picks (game, draw_date, set_no, lens, numbers, rationale, created_at) "
                         "VALUES ('toto', '2027-01-04', 1, 'x', '[1, 2, 3, 4, 5, 6]', '', '')")
        stored = lambda: json.loads(conn.execute("SELECT result FROM picks").fetchone()[0])  # noqa: E731
        db.insert_toto(conn, _draw(2, date(2027, 1, 7), [7, 8, 9, 10, 11, 12]))
        picks.score_past(conn)
        assert stored() == {"no_draw": True}
        before = conn.total_changes
        picks.score_past(conn)
        assert conn.total_changes == before                 # a quiet run changes nothing
        db.insert_toto(conn, _draw(1, date(2027, 1, 4), [1, 2, 3, 40, 41, 42]))
        assert picks.score_past(conn) == 1
        assert stored()["matched"] == 3 and stored()["group"] == 7
