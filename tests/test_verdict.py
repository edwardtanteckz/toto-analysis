"""The verdict rule: Holm adjustment, the repeat rule, fixed wording and the append-only history."""
from __future__ import annotations

import json

import pytest

from analysis import verdict


def rows_for(game, flagged=(), p_flag=1e-6, p_ok=0.5):
    return [{"id": i, "name": f"Test {i}", "stat": 1.0, "p": p_flag if i in flagged else p_ok}
            for i in verdict.VERDICT_TESTS[game]]


def draws(n, start=1000, game="toto"):
    def row(i):
        d = {"draw_no": start + i, "draw_date": f"2026-{1 + i // 28 % 12:02d}-{1 + i % 28:02d}"}
        if game == "toto":
            return {**d, **{f"n{k}": k for k in range(1, 7)}, "additional": 7}
        return {**d, "numbers": [("first", "0001")]}
    return [row(i) for i in range(n)]


def test_holm():
    assert verdict.holm([0.01, 0.04, 0.03, 0.5]) == pytest.approx([0.04, 0.09, 0.09, 0.5])
    assert verdict.adjust([0.001, 0.2]) == pytest.approx([0.004, 0.4])  # doubled: each game has half the budget


def test_no_evidence_wording():
    rec = verdict.evaluate("toto", draws(100), rows_for("toto"), [], [])
    assert rec["state"] == "no_evidence"
    assert rec["sentence"].startswith("TOTO: No evidence of bias in 100 draws up to ")
    assert "proven" not in rec["sentence"].lower() and "fair" not in rec["sentence"].lower()


def test_flag_must_repeat_after_new_draws():
    k = verdict.CONFIRM_NEW_DRAWS["toto"]
    first = verdict.evaluate("toto", draws(100), rows_for("toto", ["chi2"]), [], [])
    assert first["state"] == "watch" and f"after {k} more draws" in first["sentence"]
    # the same flag a few draws later is still only "watch": nearly the same data is no confirmation
    soon = verdict.evaluate("toto", draws(100 + k - 1), rows_for("toto", ["chi2"]), [], [first])
    assert soon["state"] == "watch" and "after 1 more draws" in soon["sentence"]
    later = verdict.evaluate("toto", draws(100 + k), rows_for("toto", ["chi2"]), [], [first, soon])
    assert later["state"] == "evidence" and "Evidence of bias" in later["sentence"]


def test_cleared_flag_restarts_the_count():
    k = verdict.CONFIRM_NEW_DRAWS["toto"]
    a = verdict.evaluate("toto", draws(100), rows_for("toto", ["chi2"]), [], [])
    b = verdict.evaluate("toto", draws(110), rows_for("toto"), [], [a])
    c = verdict.evaluate("toto", draws(100 + k), rows_for("toto", ["chi2"]), [], [a, b])
    assert c["state"] == "watch"


def test_marginal_p_not_flagged_after_adjustment():
    # 0.03 is below 0.05 on its own but not after adjusting for 6 tests and half the budget
    rec = verdict.evaluate("toto", draws(100), rows_for("toto", ["chi2"], p_flag=0.03), [], [])
    assert rec["state"] == "no_evidence"


def test_data_check_failure_is_not_updated():
    good = verdict.evaluate("fourd", draws(50, game="fourd"), rows_for("fourd"), [], [])
    fail = [{"rule": "gaps", "draws": [1020], "n": 1, "text": "4D: draw numbers missing"}]
    rec = verdict.evaluate("fourd", draws(51, game="fourd"), None, fail, [good])
    assert rec["state"] == "not_updated"
    assert rec["sentence"].startswith("4D: Not updated: data check failed (4D: draw numbers missing (rule 'gaps', draw 1020))")
    assert good["sentence"] in rec["sentence"]
    assert rec["change"].startswith("Data check failed")


def test_missing_verdict_test_is_an_error():
    with pytest.raises(ValueError, match="missing"):
        verdict.verdict_tests("toto", rows_for("toto")[1:])


def test_history_appends_only_on_change(tmp_path):
    path = tmp_path / "v.jsonl"
    results = {g: {"draws": draws(60, game=g), "tests": rows_for(g), "check": []} for g in verdict.GAMES}
    verdict.update(results, path)
    verdict.update(results, path)  # same data and state: nothing new
    lines = path.read_text().splitlines()
    assert len(lines) == 2
    results["toto"]["draws"] = draws(61)
    out = verdict.update(results, path)
    assert len(path.read_text().splitlines()) == 3
    assert path.read_text().startswith("\n".join(lines))
    assert out["current"]["toto"]["draws"]["n"] == 61
    rec = json.loads(path.read_text().splitlines()[-1])
    assert rec["data_hash"] != json.loads(lines[0])["data_hash"]


def test_correction_is_added_beside_record(tmp_path):
    path = tmp_path / "v.jsonl"
    results = {g: {"draws": draws(60, game=g), "tests": rows_for(g), "check": []} for g in verdict.GAMES}
    out = verdict.update(results, path)
    rid = out["current"]["toto"]["id"]
    before = path.read_text()
    verdict.correct(rid, "parser bug fixed in draw 1003", path)
    assert path.read_text().startswith(before)
    cor = verdict.corrections(verdict.load_history(path))
    assert cor[rid][0]["reason"] == "parser bug fixed in draw 1003"


def test_data_hash_changes_with_any_number():
    d = draws(5)
    h = verdict.data_hash("toto", d)
    d[2]["n3"] = 40
    assert verdict.data_hash("toto", d) != h
