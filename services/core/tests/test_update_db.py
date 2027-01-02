"""The update: what is stored, what waits for the next run, and what is reported."""
from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta

import pytest

from jobs import update_db
from sgpools import db, scraper

TODAY = date.today()
RESULT = scraper.TotoResult(5000, TODAY, [1, 2, 3, 4, 5, 6], 7, 1_000_000, [(g, 10, 1) for g in range(1, 8)])


@pytest.fixture
def conn(tmp_path):
    with db.session(tmp_path / "t.db") as c:
        yield c


def sync(conn, result, day=TODAY):
    def fetch(_ref):
        if isinstance(result, Exception):
            raise result
        return result
    ref = scraper.DrawRef(5000, day, "")
    return update_db._sync(conn, "TOTO", [ref], "toto_draws", fetch, db.insert_toto, TODAY - timedelta(days=30))


def test_a_complete_result_is_stored(conn):
    assert sync(conn, RESULT) == (1, []) and db.existing_draws(conn, "toto_draws") == {5000}


@pytest.mark.parametrize("prizes", [[], RESULT.prizes[:3], RESULT.prizes[:6] + [(7, 10, None)]])
def test_numbers_without_the_prize_table_wait_for_the_next_run(conn, prizes):
    assert sync(conn, replace(RESULT, prizes=prizes)) == (0, [])
    assert db.existing_draws(conn, "toto_draws") == set()
    assert sync(conn, RESULT)[0] == 1


def test_a_page_held_back_on_draw_night_is_no_problem(conn):
    assert sync(conn, ValueError("missing element .drawNumber")) == (0, [])


def test_a_past_draw_that_cannot_be_read_is_a_problem(conn):
    added, problems = sync(conn, ValueError("missing element .drawNumber"), TODAY - timedelta(days=1))
    assert added == 0 and len(problems) == 1 and "TOTO draw 5000" in problems[0] and "missing element" in problems[0]


def test_an_incomplete_4d_result_is_not_complete():
    full = scraper.FourDResult(1, TODAY, "1234", "2345", "3456", ["0001"] * 10, ["0002"] * 10)
    assert scraper.complete(full) and not scraper.complete(replace(full, starter=["0001"] * 4))


def test_one_game_failing_does_not_stop_the_other(monkeypatch, tmp_path):
    real = db.session
    monkeypatch.setattr(db, "session", lambda: real(tmp_path / "t.db"))

    def offline():
        raise OSError("offline")
    ref = scraper.DrawRef(5000, TODAY, "")
    monkeypatch.setattr(update_db, "GAMES", {
        "fourd": ("4D", offline, "fourd_draws", None, None),
        "toto": ("TOTO", lambda: [ref], "toto_draws", lambda _: RESULT, db.insert_toto)})
    added, problems = update_db.update()
    assert added == {"fourd": 0, "toto": 1} and len(problems) == 1 and "4D" in problems[0] and "offline" in problems[0]
