"""How trustworthy is each verdict test? False-alarm rate on fair data and the smallest bias it would catch.

For every test that counts toward the verdict (analysis/verdict.py), with fixed seeds:
  * False alarms: run the test on many simulated fair histories as long as the real one. A correct 5% test
    flags about 5% of them, not none, so the check is that the rate is within a binomial tolerance of 5%,
    and that the whole verdict family (Holm-adjusted) flags at most its 2.5% share per game.
  * Planted flaws: run it on histories with a known flaw of growing size and record how often it is caught
    (adjusted p < 0.05, the verdict's own rule). The smallest size caught at least 80% of the time is the
    "detectable bias" published on the verdict page.

Flaws (per game, both physical-fault shaped):
  TOTO  heavy ball     one number is (1+b) times as likely to be drawn as each other number
        carry-over     with probability c, a draw repeats one more number from the previous draw
  4D    favoured digit one digit in the first position is (1+b) times as likely as each other digit
        repeat         with probability c, one of a draw's 23 winning numbers repeats one from the previous draw

The full run (about a minute) is stored in data/calibration.json with a hash of the code it measured, and is
redone whenever that code changes. Every other day only the quick false-alarm check runs.

    python -m analysis.calibration          # quick check, or full if the code changed
    python -m analysis.calibration --full   # force the full run
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
from datetime import datetime
from pathlib import Path

import numpy as np
from scipy import stats as sps

from analysis import stats, verdict

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "calibration.json"
CODE_FILES = ("analysis/stats.py", "analysis/verdict.py", "analysis/calibration.py")
SEED = 20261231
FULL = {"null": 2000, "fair": 1000, "flawed": 200}
QUICK = {"null": 500, "fair": 300, "flawed": 0}
POWER = 0.8
LEVELS = {
    "toto": {"heavy": [0.05, 0.1, 0.2, 0.3, 0.45, 0.7, 1.0], "carry": [0.02, 0.05, 0.1, 0.2, 0.35, 0.5]},
    "fourd": {"digit": [0.01, 0.02, 0.04, 0.06, 0.1, 0.15], "repeat": [0.05, 0.1, 0.2, 0.35, 0.5, 0.75, 1.0]},
}
FLAWS = {
    "toto": {"heavy": "one number (1+b)× as likely as each other number",
             "carry": "with probability c a draw repeats one extra number from the previous draw"},
    "fourd": {"digit": "one first-position digit (1+b)× as likely as each other digit",
              "repeat": "with probability c one winning number repeats one from the previous draw"},
}
SIDES = {"chi2": "greater", "max_count": "greater", "min_count": "less", "lag1": "two", "gap_chi2": "greater",
         "ks_sum": "greater", "pos_chi2": "greater", "max_dev": "greater", "repeats": "two"}
CHUNK = 100
log = logging.getLogger("calibration")


def code_hash() -> str:
    h = hashlib.sha256()
    for f in CODE_FILES:
        h.update((ROOT / f).read_bytes())
    return h.hexdigest()[:16]


# ---------------------------------------------------------------- TOTO
def _toto_sim(n_hist: int, N: int, rng, heavy: float = 0.0, carry: float = 0.0) -> np.ndarray:
    """(S, N, 49) draw indicators; heavy: number 1's weight is 1+heavy; carry: see module doc."""
    if heavy:
        w = np.ones(stats.TOTO_N)
        w[0] += heavy
        keys = rng.random((n_hist, N, stats.TOTO_N)) ** (1 / w)  # Efraimidis-Spirakis weighted sampling
        idx = np.argpartition(-keys, stats.TOTO_K, axis=2)[..., :stats.TOTO_K]
        ind = np.zeros((n_hist, N, stats.TOTO_N), dtype=bool)
        np.put_along_axis(ind, idx, True, axis=2)
    else:
        ind = stats._simulate_toto(N, n_hist, rng)
    if carry:
        rows = np.arange(n_hist)
        for t in range(1, N):
            hit = rng.random(n_hist) < carry
            prev, cur = ind[:, t - 1], ind[:, t]
            cand_in, cand_out = prev & ~cur, cur & ~prev
            ok = hit & cand_in.any(1) & cand_out.any(1)
            if not ok.any():
                continue
            j = np.argmax(rng.random((n_hist, stats.TOTO_N)) * cand_in, axis=1)
            k = np.argmax(rng.random((n_hist, stats.TOTO_N)) * cand_out, axis=1)
            ind[rows[ok], t, j[ok]] = True
            ind[rows[ok], t, k[ok]] = False
    return ind


def _toto_stats(ind: np.ndarray, ref_cdf: np.ndarray) -> dict[str, np.ndarray]:
    st = stats._toto_stats(ind)
    h = np.apply_along_axis(lambda r: np.bincount(r, minlength=300)[:300], 1, st["sums"])
    ks = np.abs(np.cumsum(h, 1) / st["sums"].shape[1] - ref_cdf).max(1)
    return {"chi2": st["chi2"], "max_count": st["max_count"], "min_count": st["min_count"], "lag1": st["lag1"],
            "gap_chi2": st["gap_chi2"], "ks_sum": ks}


def _toto_batches(total: int, N: int, rng, ref_cdf, **flaw) -> dict[str, np.ndarray]:
    out: dict[str, list] = {}
    for start in range(0, total, CHUNK):
        st = _toto_stats(_toto_sim(min(CHUNK, total - start), N, rng, **flaw), ref_cdf)
        for k, v in st.items():
            out.setdefault(k, []).append(v)
    return {k: np.concatenate(v) for k, v in out.items()}


def _toto_ref_cdf(N: int, rng) -> np.ndarray:
    pool = np.zeros(300)
    for _ in range(4):
        pool += np.bincount(stats._toto_stats(stats._simulate_toto(N, 100, rng))["sums"].ravel(), minlength=300)[:300]
    return np.cumsum(pool) / pool.sum()


# ---------------------------------------------------------------- 4D
_UNIV = np.arange(10000)
_UD = np.stack([_UNIV // 1000, _UNIV // 100 % 10, _UNIV // 10 % 10, _UNIV % 10], 1)
_SORTED = np.sort(_UD, 1)
_DISTINCT = 1 + (np.diff(_SORTED, axis=1) != 0).sum(1)
PATTERN_CLASS = np.where(_DISTINCT == 4, 0, np.where(_DISTINCT == 3, 1, 2))  # all different / one pair / rest
PATTERN_P = np.bincount(PATTERN_CLASS, minlength=3) / 10000


def _fourd_sim(N: int, rng, digit: float = 0.0, repeat: float = 0.0) -> np.ndarray:
    """(N, 23) winning numbers as ints; index 0 of each draw is the first prize."""
    if digit:
        p = np.ones(10)
        p[7] += digit
        d1 = rng.choice(10, size=(N, 23), p=p / p.sum())
        nums = d1 * 1000 + rng.integers(0, 1000, size=(N, 23))
    else:
        nums = rng.integers(0, 10000, size=(N, 23))
    if repeat:
        hit = np.nonzero(rng.random(N - 1) < repeat)[0] + 1
        nums[hit, rng.integers(0, 23, len(hit))] = nums[hit - 1, rng.integers(0, 23, len(hit))]
    return nums


def _fourd_stats(nums: np.ndarray) -> dict[str, float]:
    flat = nums.ravel()
    M = len(flat)
    pc = np.stack([np.bincount(_UD[flat, p], minlength=10) for p in range(4)])
    exp = M / 10
    pat = np.bincount(PATTERN_CLASS[flat], minlength=3)
    e = PATTERN_P * M
    first = nums[:, 0] >= 5000
    return {"pos_chi2": float(((pc - exp) ** 2 / exp).sum()), "max_dev": float(np.abs(pc - exp).max()),
            "pattern": float(((pat - e) ** 2 / e).sum()), "repeats": float(M - np.count_nonzero(np.bincount(flat, minlength=10000))),
            "runs_first": float(stats.runs_z(first))}


def _fourd_batch(total: int, N: int, rng, **flaw) -> dict[str, np.ndarray]:
    rows = [_fourd_stats(_fourd_sim(N, rng, **flaw)) for _ in range(total)]
    return {k: np.array([r[k] for r in rows]) for k in rows[0]} if rows else {}


# ---------------------------------------------------------------- p-values, rates
def _pvalues(game: str, st: dict[str, np.ndarray], null: dict[str, np.ndarray]) -> np.ndarray:
    """(R, tests) p-values in VERDICT_TESTS order, computed the way analysis/stats.py computes them."""
    cols = []
    for tid in verdict.VERDICT_TESTS[game]:
        x = st[tid]
        if tid == "pattern":
            cols.append(sps.chi2.sf(x, 2))
        elif tid == "runs_first":
            cols.append(2 * sps.norm.sf(np.abs(x)))
        else:
            cols.append(np.array([stats.emp_p(v, null[tid], SIDES[tid]) for v in x]))
    return np.stack(cols, 1)


def _rates(game: str, P: np.ndarray) -> dict:
    adj = np.array([verdict.adjust(list(row)) for row in P])
    return {"raw": (P < verdict.ALPHA).mean(0).tolist(), "adj": (adj < verdict.ALPHA).mean(0).tolist(),
            "family": float((adj < verdict.ALPHA).any(1).mean())}


def tolerance(rate: float, n: int, z: float = 3.29) -> tuple[float, float]:
    """Two-sided 99.9% binomial band around `rate` for n trials."""
    half = z * np.sqrt(rate * (1 - rate) / n)
    return max(0.0, rate - half), rate + half


def run_game(game: str, N: int, n: dict, rng) -> dict:
    if game == "toto":
        ref = _toto_ref_cdf(N, rng)
        batch = lambda total, **f: _toto_batches(total, N, rng, ref, **f)  # noqa: E731
    else:
        batch = lambda total, **f: _fourd_batch(total, N, rng, **f)  # noqa: E731
    null = batch(n["null"])
    fair = _rates(game, _pvalues(game, batch(n["fair"]), null))
    lo, hi = tolerance(verdict.ALPHA, n["fair"])
    fam_hi = tolerance(verdict.ALPHA / 2, n["fair"])[1]
    ids = list(verdict.VERDICT_TESTS[game])
    out = {
        "n_draws": N, "fair_histories": n["fair"], "null_histories": n["null"],
        "false_alarm": [{"id": t, "raw": float(r), "adj": float(a), "ok": bool(lo <= r <= hi)}
                        for t, r, a in zip(ids, fair["raw"], fair["adj"])],
        "family_false_alarm": float(fair["family"]), "family_ok": bool(fair["family"] <= fam_hi),
        "tolerance": [float(lo), float(hi)], "family_limit": verdict.ALPHA / 2, "family_tolerance": float(fam_hi),
    }
    out["ok"] = bool(all(r["ok"] for r in out["false_alarm"]) and out["family_ok"])
    if n["flawed"]:
        flaws = {}
        for flaw, levels in LEVELS[game].items():
            curve = []
            for lv in levels:
                r = _rates(game, _pvalues(game, batch(n["flawed"], **{flaw: lv}), null))
                curve.append({"level": lv, "adj": r["adj"], "family": r["family"]})
            flaws[flaw] = {"what": FLAWS[game][flaw], "curve": curve,
                           "detectable": {t: next((c["level"] for c in curve if c["adj"][i] >= POWER), None)
                                          for i, t in enumerate(ids)},
                           "detectable_family": next((c["level"] for c in curve if c["family"] >= POWER), None)}
        out["flaws"] = flaws
    return out


def run(n_draws: dict[str, int], full: bool | None = None, path: Path = OUT, write: bool = True) -> dict:
    """Quick false-alarm check every time; the full run (with planted flaws) when the code changed,
    or when asked. Returns the stored result with this run's quick check under 'latest'."""
    saved = json.loads(path.read_text()) if path.exists() else None
    ch = code_hash()
    if full is None:
        full = saved is None or saved.get("code_hash") != ch
    n = FULL if full else QUICK
    rng = np.random.default_rng(SEED)
    res = {g: run_game(g, n_draws[g], n, rng) for g in verdict.GAMES}
    stamp = datetime.now().isoformat(timespec="seconds")
    if full:
        saved = {"code_hash": ch, "measured_at": stamp, "settings": n, "games": res, "power": POWER}
    saved["latest"] = {"at": stamp, "full": full, "ok": all(r["ok"] for r in res.values()),
                       "games": {g: {k: r[k] for k in ("n_draws", "fair_histories", "false_alarm", "family_false_alarm",
                                                       "family_ok", "ok", "tolerance")} for g, r in res.items()}}
    if write:
        path.write_text(json.dumps(saved, indent=1, default=_plain))
    return saved


def _plain(o):
    """numpy scalars that slipped through, as plain JSON values."""
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return float(o)
    raise TypeError(type(o))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--full", action="store_true", help="run the planted-flaw curves even if the code is unchanged")
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    from sgpools import db
    conn = db.connect()
    try:
        n = {"toto": len(stats.load_toto(conn)), "fourd": len(stats.load_fourd(conn))}
    finally:
        conn.close()
    res = run(n, full=True if args.full else None)
    for g, r in res["latest"]["games"].items():
        print(g, "ok" if r["ok"] else "FAILED", "family false-alarm", r["family_false_alarm"],
              [(x["id"], round(x["raw"], 3)) for x in r["false_alarm"]])
    if not res["latest"]["ok"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
