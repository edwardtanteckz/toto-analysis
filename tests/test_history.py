"""The monthly test history behind the home page's bars."""
from __future__ import annotations

import json

import pytest

from analysis import history, verdict


def toto(n, start=(2026, 1)):
    """Two draws a month from the start month."""
    out = []
    for i in range(n):
        m = start[1] - 1 + i // 2
        out.append({"draw_no": 1000 + i, "draw_date": f"{start[0] + m // 12}-{m % 12 + 1:02d}-{5 + 10 * (i % 2):02d}",
                    **{f"n{k}": k for k in range(1, 7)}, "additional": 7})
    return out


@pytest.fixture
def setup(monkeypatch):
    """Fast stand-in tests that count their calls, plus draws and a current verdict for both games."""
    calls = []

    def fake(game):
        def analyse(draws, sims):
            calls.append((game, len(draws)))
            return {"tests": [{"id": i, "p": 0.5} for i in verdict.VERDICT_TESTS[game]] + [{"id": "other", "p": 0.0}]}
        return analyse
    monkeypatch.setattr(history, "ANALYSE", {g: fake(g) for g in verdict.GAMES})
    fourd = [{**d, "numbers": [("first", "0001")]} for d in toto(12)]
    draws = {"toto": toto(12), "fourd": fourd}
    current = {g: {"draws": {"n": 12}, "tests": [{"id": i, "name": i, "p": 0.25, "p_adj": 1.0, "flagged": False}
                                                 for i in verdict.VERDICT_TESTS[g]]} for g in verdict.GAMES}
    return draws, current, calls


def test_last_months():
    assert history.last_months(toto(12), 3) == ["2026-04", "2026-05", "2026-06"]
    assert history.last_months(toto(12), 24)[0] == "2026-01"                       # never before the first draw
    assert history.last_months(toto(6, (2025, 11)), 24) == ["2025-11", "2025-12", "2026-01"]  # across a year end


def test_newest_month_is_the_current_verdict(setup, tmp_path):
    draws, current, _ = setup
    out = history.run(draws, current, tmp_path / "h.json")
    for g in verdict.GAMES:
        assert [r["month"] for r in out[g]] == [f"2026-0{m}" for m in range(1, 7)]
        assert [r["n"] for r in out[g]] == [2, 4, 6, 8, 10, 12]
        assert [t["p"] for t in out[g][-1]["tests"]] == [0.25] * len(verdict.VERDICT_TESTS[g])
        assert {t["id"] for t in out[g][0]["tests"]} == set(verdict.VERDICT_TESTS[g])  # only the tests that count


def test_finished_months_are_cached(setup, tmp_path):
    draws, current, calls = setup
    path = tmp_path / "h.json"
    first = history.run(draws, current, path)
    assert len(calls) == 10
    assert history.run(draws, current, path) == first and len(calls) == 10
    draws["toto"][4]["n1"] = 49                       # a corrected March draw re-runs TOTO from March on
    history.run(draws, current, path)
    assert calls[10:] == [("toto", 6), ("toto", 8), ("toto", 10)]
    saved = json.loads(path.read_text())
    saved["code_key"] = "old"
    path.write_text(json.dumps(saved))
    history.run(draws, current, path)                 # changed test code re-runs everything
    assert len(calls) == 23


def test_failed_check_leaves_the_newest_month_out(setup, tmp_path):
    draws, current, _ = setup
    current["toto"] = {"tests": [], "draws": {}}
    out = history.run(draws, current, tmp_path / "h.json", write=False)
    assert out["toto"][-1]["month"] == "2026-05" and out["fourd"][-1]["month"] == "2026-06"
    assert not (tmp_path / "h.json").exists()
