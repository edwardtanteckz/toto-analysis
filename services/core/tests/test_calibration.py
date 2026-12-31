"""The verdict tests on simulated data, with fixed seeds: fair histories are not flagged more often than the
target, and planted flaws are caught. Small versions of analysis/calibration.py so the suite stays fast."""
from __future__ import annotations

import numpy as np

from analysis import calibration, verdict


def test_false_alarm_within_tolerance_and_flaws_caught():
    rng = np.random.default_rng(7)
    n = {"null": 300, "fair": 300, "flawed": 0}
    for game, N in (("toto", 1000), ("fourd", 1500)):
        r = calibration.run_game(game, N, n, rng)
        # A correct 5% test flags about 5% of fair histories, not none: check the rate, not every sample.
        assert r["ok"], (game, r["false_alarm"], r["family_false_alarm"])
        assert 0 < max(t["raw"] for t in r["false_alarm"])


def _adj_flagged(game, st, null):
    P = calibration._pvalues(game, st, null)
    return np.array([np.array(verdict.adjust(list(row))) < verdict.ALPHA for row in P])


def test_heavy_ball_caught_by_frequency_tests():
    rng = np.random.default_rng(11)
    N = 1000
    ref = calibration._toto_ref_cdf(N, rng)
    null = calibration._toto_batches(300, N, rng, ref)
    flagged = _adj_flagged("toto", calibration._toto_batches(40, N, rng, ref, heavy=1.0), null)
    ids = list(verdict.VERDICT_TESTS["toto"])
    assert flagged[:, ids.index("max_count")].mean() >= 0.8
    assert flagged.any(1).mean() >= 0.8


def test_carry_over_caught_by_serial_test():
    rng = np.random.default_rng(12)
    N = 1000
    ref = calibration._toto_ref_cdf(N, rng)
    null = calibration._toto_batches(300, N, rng, ref)
    flagged = _adj_flagged("toto", calibration._toto_batches(40, N, rng, ref, carry=0.3), null)
    assert flagged[:, list(verdict.VERDICT_TESTS["toto"]).index("lag1")].mean() >= 0.8


def test_favoured_digit_caught():
    rng = np.random.default_rng(13)
    null = calibration._fourd_batch(300, 2000, rng)
    flagged = _adj_flagged("fourd", calibration._fourd_batch(40, 2000, rng, digit=0.15), null)
    assert flagged.any(1).mean() >= 0.8


def test_pattern_probabilities_exact():
    assert calibration.PATTERN_P.tolist() == [0.504, 0.432, 0.064]


def test_result_is_written_as_json(tmp_path, monkeypatch):
    """The stored file must be plain JSON (numpy values once broke the daily job here)."""
    import json
    monkeypatch.setattr(calibration, "FULL", {"null": 50, "fair": 30, "flawed": 5})
    path = tmp_path / "calibration.json"
    calibration.run({"toto": 200, "fourd": 300}, full=True, path=path)
    saved = json.loads(path.read_text())
    assert isinstance(saved["latest"]["ok"], bool)
    assert set(saved["games"]) == {"toto", "fourd"} and "flaws" in saved["games"]["toto"]
    calibration.run({"toto": 200, "fourd": 300}, path=path)  # quick check against the stored run
    assert json.loads(path.read_text())["latest"]["full"] is False
