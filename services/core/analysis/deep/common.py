"""Shared helpers for the deep tests."""
from __future__ import annotations

from math import comb

import numpy as np

from analysis.stats import TOTO_K, TOTO_N, bh_adjust, emp_p  # noqa: F401  (re-exported)

SEED = 20261218
TOTO_COMBOS = comb(TOTO_N, TOTO_K)  # 13,983,816


def test(id_: str, name: str, question: str, stat, p, note: str = "") -> dict:
    return {"id": id_, "name": name, "question": question,
            "stat": None if stat is None else float(stat), "p": None if p is None else float(p), "note": note}


def finish(tests: list[dict]) -> list[dict]:
    """Benjamini-Hochberg across the tests that produced a p-value; adds q_bh and ok."""
    live = [t for t in tests if t["p"] is not None]
    for t, q in zip(live, bh_adjust([t["p"] for t in live])):
        t["q_bh"] = q
        t["ok"] = q >= 0.05
    for t in tests:
        t.setdefault("q_bh", None)
        t.setdefault("ok", None)
    return tests


def toto_main(draws: list[dict]) -> np.ndarray:
    """(N, 6) sorted main numbers, 1-49."""
    return np.sort(np.array([[d[f"n{i}"] for i in range(1, 7)] for d in draws], dtype=np.int64), axis=1)


def toto_indicator(main: np.ndarray) -> np.ndarray:
    ind = np.zeros((len(main), TOTO_N), dtype=bool)
    ind[np.arange(len(main))[:, None], main - 1] = True
    return ind


def simulate_toto_main(n: int, rng) -> np.ndarray:
    """(n, 6) sorted fair 6-from-49 draws."""
    keys = rng.random((n, TOTO_N))
    return np.sort(np.argpartition(keys, TOTO_K, axis=1)[:, :TOTO_K] + 1, axis=1)


_BINOM = np.array([[comb(c, i) for i in range(TOTO_K + 1)] for c in range(TOTO_N + 1)], dtype=np.int64)


def toto_rank(main: np.ndarray) -> np.ndarray:
    """Colex rank of each sorted 6-subset: a fair draw is uniform on 0 .. C(49,6)-1."""
    return sum(_BINOM[main[:, i] - 1, i + 1] for i in range(TOTO_K))


def fourd_top3(draws: list[dict]) -> np.ndarray:
    """(N, 3) first/second/third prize as ints. Starter and consolation numbers are published sorted,
    so only the top three keep a meaningful order."""
    out = []
    for d in draws:
        m = {c: n for c, n in d["numbers"] if c in ("first", "second", "third")}
        if len(m) == 3:
            out.append([int(m["first"]), int(m["second"]), int(m["third"])])
    return np.array(out, dtype=np.int64)


def fourd_all(draws: list[dict]) -> np.ndarray:
    """(N, 23) every winning number per draw as ints (draws with a different count are skipped)."""
    return np.array([[int(n) for _, n in d["numbers"]] for d in draws if len(d["numbers"]) == 23], dtype=np.int64)


def digits_of(nums: np.ndarray) -> np.ndarray:
    """(..., 4) digits, thousands first."""
    return np.stack([nums // 1000, nums // 100 % 10, nums // 10 % 10, nums % 10], axis=-1)


def thin(n: int, max_points: int = 300) -> np.ndarray:
    """Evenly spaced indices into a series of length n, always including the last."""
    if n <= max_points:
        return np.arange(n)
    return np.unique(np.r_[np.linspace(0, n - 1, max_points).astype(int), n - 1])
