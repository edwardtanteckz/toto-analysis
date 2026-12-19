"""Software-generator forensics: do the results look like the output of a pseudorandom number generator?

Singapore Pools draws are physical (balls and machines), so nothing should show up here. The tests
are the ones that break real software generators, pointed at the draw history:

  autocorrelation   does one draw's value correlate with the value k draws later? (Ljung-Box, lags 1-20)
  hidden period     does the sequence cycle? Fisher's g test on the periodogram's largest peak
  LCG fit           is there a multiplier a with x[t+1] - x[t] = a * (x[t] - x[t-1]) mod m more often than chance?
                    (true for every linear congruential generator that outputs its whole state)
  successor check   does the same value always lead to the same next value? (any generator whose output is its state)
  seed replay       re-run Python's and numpy's generators from obvious seeds (the date, the draw number,
                    the draw's clock time) and see whether they reproduce the result

The sequence is the draw's rank among all C(49,6) sets (TOTO) or the 1st prize number (4D), both
uniform under fairness. A linear-complexity test (shift-register generators) is in the bit tests.
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone
from math import comb

import numpy as np
from scipy import stats as sps

from .common import SEED, TOTO_COMBOS, TOTO_K, TOTO_N, emp_p, finish, fourd_top3, test, toto_main, toto_rank

SGT = timezone(timedelta(hours=8))
LAGS = 20


def _acf(u: np.ndarray, lags: int = LAGS) -> np.ndarray:
    x = u - u.mean()
    den = (x * x).sum()
    return np.array([(x[k:] * x[:-k]).sum() / den for k in range(1, lags + 1)])


def _ljung_box(u):
    n = len(u)
    r = _acf(u)
    q = n * (n + 2) * (r ** 2 / (n - np.arange(1, LAGS + 1))).sum()
    return r, float(q), float(sps.chi2.sf(q, LAGS))


def _fisher_g(u):
    x = u - u.mean()
    per = np.abs(np.fft.rfft(x))[1:] ** 2
    if len(x) % 2 == 0:
        per = per[:-1]
    m = len(per)
    g = per.max() / per.sum()
    # exact tail of Fisher's g (alternating series; the first terms are enough for a p-value)
    p, k = 0.0, 1
    while k <= m and k * g < 1 and k <= 50:
        p += (-1) ** (k - 1) * comb(m, k) * (1 - k * g) ** (m - 1)
        k += 1
    period = len(x) / (1 + int(per.argmax()))
    return float(g), float(np.clip(p, 0, 1)), float(period)


def _lcg_best(x: np.ndarray, m: int) -> tuple[int, int]:
    """Best multiplier for d[t+1] = a * d[t] (mod m) over all a, and how many transitions it explains."""
    d = np.diff(x) % m
    d0, d1 = d[:-1].astype(np.int64), d[1:].astype(np.int64)
    best_a, best = 0, -1
    for start in range(0, m, 500):
        a = np.arange(start, min(m, start + 500), dtype=np.int64)[:, None]
        c = ((a * d0 - d1) % m == 0).sum(1)
        i = int(c.argmax())
        if c[i] > best:
            best_a, best = int(a[i, 0]), int(c[i])
    return best_a, best


def _successor(x: np.ndarray, space: int) -> tuple[int, float, float]:
    """Pairs of equal values whose next values are also equal, vs the number expected by chance."""
    order = np.argsort(x[:-1], kind="stable")
    xs, nxt = x[:-1][order], x[1:][order]
    pairs = same = 0
    i = 0
    while i < len(xs):
        j = i
        while j < len(xs) and xs[j] == xs[i]:
            j += 1
        if j - i > 1:
            grp = nxt[i:j]
            pairs += (j - i) * (j - i - 1) // 2
            _, cnt = np.unique(grp, return_counts=True)
            same += int((cnt * (cnt - 1) // 2).sum())
        i = j
    lam = pairs / space
    return same, lam, float(sps.poisson.sf(same - 1, lam)) if pairs else 1.0


def _seeds_for(draw: dict) -> list[int]:
    y, mo, d = (int(v) for v in draw["draw_date"].split("-"))
    ts = int(datetime(y, mo, d, 18, 30, tzinfo=SGT).timestamp())
    return [y * 10000 + mo * 100 + d, d * 1000000 + mo * 10000 + y, draw["draw_no"]] + list(range(ts - 15, ts + 16))


def _replay_toto(draws, main):
    """Best match between a draw and what a seeded generator would have produced for it."""
    best, tries = np.zeros(7, dtype=np.int64), 0
    pool = range(1, TOTO_N + 1)
    for d, row in zip(draws, main):
        real = set(row.tolist())
        for seed in _seeds_for(d):
            cands = (random.Random(seed).sample(pool, TOTO_K),
                     np.random.RandomState(seed % 2 ** 32).choice(TOTO_N, TOTO_K, replace=False) + 1)
            for c in cands:
                best[len(real.intersection(int(v) for v in c))] += 1
                tries += 1
    top = int(np.flatnonzero(best).max())
    p_one = float(sps.hypergeom.sf(top - 1, TOTO_N, TOTO_K, TOTO_K))
    return {"tries": tries, "best": top, "label": f"{top} of 6 numbers", "count_best": int(best[top]),
            "p": float(1 - (1 - p_one) ** tries), "expected_best_count": tries * p_one}


def _replay_fourd(draws, top3):
    """A seeded generator must give 1st, 2nd and 3rd prize as its first three numbers."""
    hits = np.zeros(4, dtype=np.int64)
    tries = 0
    for d, row in zip(draws, top3):
        for seed in _seeds_for(d):
            r = random.Random(seed)
            a = [r.randrange(10000) for _ in range(3)]
            b = np.random.RandomState(seed % 2 ** 32).randint(0, 10000, 3)
            for c in (a, b):
                k = 0
                while k < 3 and int(c[k]) == int(row[k]):
                    k += 1
                hits[k] += 1
                tries += 1
    top = int(np.flatnonzero(hits).max())
    p_one = 1e-4 ** top
    return {"tries": tries, "best": top, "label": f"first {top} of the top 3 prizes", "count_best": int(hits[top]),
            "p": float(1 - (1 - p_one) ** tries) if top else 1.0, "expected_best_count": tries * p_one}


def _analyse(u, ints, space, replay, rng, lcg_mod, lcg_sims=20):
    r, q, p_lb = _ljung_box(u)
    g, p_g, period = _fisher_g(u)
    tests = [
        test("ljung", "Autocorrelation, lags 1-20 (Ljung-Box)", "Does a draw's value correlate with the values of later draws?", q, p_lb),
        test("fisher", "Hidden period (Fisher's g)", "Does the sequence repeat on a cycle?", g, p_g,
             note=f"strongest cycle: every {period:.1f} draws"),
    ]
    extra = {}
    if lcg_mod:
        a, cnt = _lcg_best(ints, lcg_mod)
        null = np.array([_lcg_best(rng.integers(0, lcg_mod, len(ints)), lcg_mod)[1] for _ in range(lcg_sims)])
        tests.append(test("lcg", f"Linear congruential fit (mod {lcg_mod:,})", "Does one multiplier explain the step from each number to the next?",
                          cnt, emp_p(cnt, null), note=f"best multiplier {a} explains {cnt} of {len(ints) - 2} steps; fair sequences reach {int(null.max())}"))
        extra["lcg"] = {"multiplier": a, "explained": cnt, "steps": len(ints) - 2, "null_max": int(null.max())}
    same, lam, p_s = _successor(ints, space)
    tests.append(test("successor", "Same value, same successor", "When a value comes up again, is it followed by the same value as before?",
                      same, p_s, note=f"{same} repeats seen, {lam:.3f} expected by chance"))
    tests.append(test("replay", "Seed replay (Python and numpy generators)", "Does a standard generator seeded with the date, draw number or draw time reproduce the result?",
                      replay["best"], replay["p"],
                      note=f"best match in {replay['tries']:,} tries: {replay['label']} ({replay['count_best']} times, {replay['expected_best_count']:.1f} expected by chance)"))
    return {"tests": finish(tests), "acf": {"r": r.tolist(), "band": float(1.96 / np.sqrt(len(u)))},
            "replay": replay, "n": int(len(u)), **extra}


def _control(n, rng):
    """Positive control: a small linear congruential generator (the kind in old C libraries)."""
    x = np.empty(n, dtype=np.int64)
    s = 1234
    for i in range(n):
        s = (s * 421 + 1663) % 10000
        x[i] = s
    r, q, p_lb = _ljung_box(x / 10000)
    a, cnt = _lcg_best(x, 10000)
    same, lam, p_s = _successor(x, 10000)
    return {"what": "a toy linear congruential generator, x -> (421x + 1663) mod 10000",
            "lcg_found": a, "lcg_explained": cnt, "steps": n - 2, "successor_repeats": same, "ljung_p": p_lb}


def analyse_toto(draws: list[dict]) -> dict:
    rng = np.random.default_rng(SEED + 7)
    main = toto_main(draws)
    rank = toto_rank(main)
    out = _analyse(rank / TOTO_COMBOS, rank, TOTO_COMBOS, _replay_toto(draws, main), rng, lcg_mod=0)
    out["sequence"] = "each draw's rank among the 13,983,816 possible sets"
    out["control"] = _control(len(main), rng)
    return out


def analyse_fourd(draws: list[dict]) -> dict:
    rng = np.random.default_rng(SEED + 8)
    kept = [d for d in draws if sum(c in ("first", "second", "third") for c, _ in d["numbers"]) == 3]
    top3 = fourd_top3(kept)
    first = top3[:, 0]
    out = _analyse(first / 10000, first, 10000, _replay_fourd(kept, top3), rng, lcg_mod=10000)
    out["sequence"] = "the 1st prize number of each draw"
    out["control"] = _control(len(first), rng)
    return out
