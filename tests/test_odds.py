"""Odds and return: exact combinatorics and fixed 4D prizes."""
from __future__ import annotations

from math import comb

import trust_pages
from analysis import picks


def test_toto_group_combinations():
    c = trust_pages.toto_group_combos()
    assert c == {1: 1, 2: 6, 3: 252, 4: 630, 5: 12_915, 6: 17_220, 7: 229_600}
    assert sum(c.values()) == sum(comb(6, k) * comb(43, 6 - k) for k in range(3, 7))
    assert abs(sum(c.values()) / picks.TOTO_ODDS - picks.P_TOTO_ANY) < 1e-12


def test_fourd_returns():
    from sgpools import db
    conn = db.connect()
    try:
        o = trust_pages.odds_data(conn)
    finally:
        conn.close()
    assert round(o["big_return"], 4) == 0.659
    assert round(o["small_return"], 4) == 0.58
    assert 0.4 < o["toto_return"] < 0.7
    fixed = {g["group"]: g["median"] for g in o["groups"] if g["fixed"]}
    assert fixed == {5: 50, 6: 25, 7: 10}
