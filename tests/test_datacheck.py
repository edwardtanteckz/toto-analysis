"""Data checks: each rule catches its fault and passes clean data."""
from __future__ import annotations

from datetime import date

from analysis import datacheck


def toto(no, d, nums=(1, 2, 3, 4, 5, 6), add=7):
    return {"draw_no": no, "draw_date": d, **{f"n{i}": n for i, n in enumerate(nums, 1)}, "additional": add}


def fourd(no, d, numbers=None):
    numbers = numbers or ([("first", "0001"), ("second", "0002"), ("third", "0003")]
                          + [("starter", f"{i:04d}") for i in range(10)] + [("consolation", f"{i:04d}") for i in range(10)])
    return {"draw_no": no, "draw_date": d, "numbers": numbers}


def rules(fails):
    return {f["rule"] for f in fails}


def test_clean_data_passes():
    assert datacheck.check_toto([toto(1, "2026-12-21"), toto(2, "2026-12-24")], date(2026, 12, 28)) == []
    assert datacheck.check_fourd([fourd(1, "2026-12-26"), fourd(2, "2026-12-27")], date(2026, 12, 28)) == []


def test_toto_rules():
    assert rules(datacheck.check_toto([toto(1, "2026-12-21", nums=(1, 2, 3, 4, 5, 50))])) == {"range"}
    assert rules(datacheck.check_toto([toto(1, "2026-12-21", nums=(1, 1, 3, 4, 5, 6))])) == {"repeats"}
    assert rules(datacheck.check_toto([toto(1, "2026-12-21", add=6)])) == {"repeats"}
    assert rules(datacheck.check_toto([toto(1, "2026-12-21"), toto(2, "2026-12-21")])) == {"duplicates", "order"}
    assert rules(datacheck.check_toto([toto(1, "2026-12-24"), toto(2, "2026-12-21")])) == {"order"}
    fails = datacheck.check_toto([toto(1, "2026-12-21"), toto(4, "2026-12-28")])
    assert rules(fails) == {"gaps"} and fails[0]["draws"] == [2, 3]
    assert rules(datacheck.check_toto([toto(1, "2026-12-01")], date(2026, 12, 28))) == {"age"}


def test_fourd_rules():
    bad = fourd(1, "2026-12-26")
    bad["numbers"][0] = ("first", "361")
    assert rules(datacheck.check_fourd([bad])) == {"range"}
    short = fourd(1, "2026-12-26")
    short["numbers"] = short["numbers"][:-1]
    assert rules(datacheck.check_fourd([short])) == {"count"}


def test_summary_names_rule_and_draw():
    s = datacheck.summary(datacheck.check_toto([toto(7, "2026-12-21", nums=(1, 2, 3, 4, 5, 99))]))
    assert "rule 'range'" in s and "draw 7" in s
