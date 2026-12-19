"""Machine-learning two-sample test: can a neural network tell the real history from fair simulations?

This is the sound way to point ML at lottery data. Instead of asking a model to predict the next draw
(it cannot, and an over-fitted model will happily pretend), ask a classifier to separate real draws
from simulated fair draws. If the real history has any structure a network can learn - within a draw
or carried over from the draw before - the classifier beats 50% on draws it has not seen.

  1. Features for each draw: the draw itself, how it relates to the draws before it, and a few summaries.
  2. Train a small neural network (numpy, one hidden layer) on the first 70% of the real history
     (label 1) against simulated fair histories (label 0).
  3. Score it on the last 30% of the real history against a fresh simulation: AUC, 0.5 = cannot tell.
  4. Null distribution: repeat the whole procedure with a simulated history in place of the real one.
     The p-value is how often a fair history looks at least as "learnable" as the real one.

The same procedure on a deliberately flawed history (positive control) shows the network can detect
a modest flaw with this much data.
"""
from __future__ import annotations

import numpy as np

from .common import SEED, TOTO_N, digits_of, emp_p, fourd_all, simulate_toto_main, toto_indicator, toto_main

TRAIN_FRAC = 0.7
NEG_HISTORIES = 2


# ---------------------------------------------------------------- features
def toto_features(main: np.ndarray) -> np.ndarray:
    """One row per draw (from the 4th on): which numbers came up, how the draw relates to the three
    draws before it, and a few shape summaries."""
    ind = toto_indicator(main).astype(np.float32)
    cur = ind[3:]
    m = main[3:].astype(np.float32)
    near = np.zeros_like(ind)                         # numbers next to one drawn in the previous draw
    near[:, 1:] += ind[:, :-1]
    near[:, :-1] += ind[:, 1:]
    carry = np.stack([(cur * ind[3 - k: len(ind) - k]).sum(1) / 6 for k in (1, 2, 3)]
                     + [(cur * np.minimum(near[2:-1], 1)).sum(1) / 6], axis=1)
    shape = np.stack([m.sum(1) / 300, (m % 2).sum(1) / 6, (m[:, -1] - m[:, 0]) / 48, np.diff(m, axis=1).min(1) / 8], axis=1)
    decades = np.stack([((main[3:] - 1) // 10 == k).sum(1) for k in range(5)], axis=1) / 6
    last = np.stack([(main[3:] % 10 == k).sum(1) for k in range(10)], axis=1) / 6
    return np.concatenate([cur, carry, shape, decades, last], axis=1).astype(np.float32)


def fourd_features(nums: np.ndarray) -> np.ndarray:
    """nums: (N, 23) with 1st, 2nd, 3rd prize in the first three columns. One row per draw (from the 2nd on)."""
    n = len(nums)
    dig = digits_of(nums)                                              # (N,23,4)
    onehot = np.eye(10, dtype=np.float32)[dig]                         # (N,23,4,10)
    histo = onehot.mean(1).reshape(n, -1)[1:]                          # digit share per position, all 23
    first = onehot[1:, 0].reshape(n - 1, -1)                           # 1st prize digits
    same_digit = (dig[1:, :3] == dig[:-1, :3]).reshape(n - 1, -1)      # top-3 digits equal to the previous draw's
    shared = (nums[1:, :, None] == nums[:-1, None, :]).any(2).sum(1)[:, None] / 23
    srt = np.sort(nums[1:], axis=1)
    distinct = (1 + (np.diff(srt, axis=1) != 0).sum(1))[:, None] / 23
    dsum = dig[1:, :3].sum(2) / 36
    return np.concatenate([histo, first, same_digit, shared, distinct, dsum], axis=1).astype(np.float32)


def fourd_matrix(draws: list[dict]) -> np.ndarray:
    """(N, 23) with 1st, 2nd, 3rd first, then the rest."""
    order = {"first": 0, "second": 1, "third": 2, "starter": 3, "consolation": 4}
    rows = []
    for d in draws:
        if len(d["numbers"]) == 23:
            rows.append([int(n) for _, n in sorted(d["numbers"], key=lambda t: order[t[0]])])
    return np.array(rows, dtype=np.int64)


def simulate_fourd(n: int, rng) -> np.ndarray:
    nums = rng.integers(0, 10000, (n, 23))
    nums[:, 3:13].sort(axis=1)        # starters and consolations are published sorted
    nums[:, 13:].sort(axis=1)
    return nums


# ---------------------------------------------------------------- positive controls
def flawed_toto(n: int, rng) -> np.ndarray:
    """Half of the draws carry over one extra number from the draw before."""
    main = simulate_toto_main(n, rng)
    for i in range(1, n):
        if rng.random() < 0.5:
            row = main[i].copy()
            fresh = np.flatnonzero(~np.isin(row, main[i - 1]))
            pool = np.setdiff1d(main[i - 1], row)
            if len(fresh) and len(pool):
                row[rng.choice(fresh)] = rng.choice(pool)
                main[i] = np.sort(row)
    return main


def flawed_fourd(n: int, rng) -> np.ndarray:
    """20% of 1st prizes copy the last digit of the previous 1st prize."""
    nums = simulate_fourd(n, rng)
    for i in range(1, n):
        if rng.random() < 0.20:
            nums[i, 0] = nums[i, 0] // 10 * 10 + nums[i - 1, 0] % 10
    return nums


# ---------------------------------------------------------------- tiny MLP
def _train_mlp(X, y, w, rng, hidden=16, steps=100, lr=1e-2, l2=1e-2):
    d = X.shape[1]
    W1 = rng.normal(0, np.sqrt(2 / d), (d, hidden)).astype(np.float32)
    b1 = np.zeros(hidden, np.float32)
    W2 = rng.normal(0, np.sqrt(1 / hidden), hidden).astype(np.float32)
    b2 = np.float32(0)
    params = [W1, b1, W2, b2]
    m = [np.zeros_like(p) for p in params]
    v = [np.zeros_like(p) for p in params]
    w = (w / w.sum()).astype(np.float32)
    for t in range(1, steps + 1):
        h = np.maximum(X @ params[0] + params[1], 0)
        p = 1 / (1 + np.exp(-(h @ params[2] + params[3])))
        g = (p - y) * w
        gh = np.outer(g, params[2]) * (h > 0)
        grads = [X.T @ gh + l2 * params[0], gh.sum(0), h.T @ g + l2 * params[2], g.sum()]
        for i, gr in enumerate(grads):                                # Adam
            m[i] = 0.9 * m[i] + 0.1 * gr
            v[i] = 0.999 * v[i] + 0.001 * gr * gr
            params[i] = params[i] - lr * (m[i] / (1 - 0.9 ** t)) / (np.sqrt(v[i] / (1 - 0.999 ** t)) + 1e-8)
    return params


def _predict(params, X):
    h = np.maximum(X @ params[0] + params[1], 0)
    return h @ params[2] + params[3]


def _auc(score, y):
    order = np.argsort(score, kind="mergesort")
    ranks = np.empty(len(score))
    ranks[order] = np.arange(1, len(score) + 1)
    pos = y == 1
    return float((ranks[pos].sum() - pos.sum() * (pos.sum() + 1) / 2) / (pos.sum() * (~pos).sum()))


def _one_run(target_feats, n, simulate, features, rng) -> tuple[float, float]:
    """Train on the first 70% of `target_feats` vs simulations; return held-out (AUC, accuracy)."""
    cut = int(len(target_feats) * TRAIN_FRAC)
    negs = [features(simulate(n, rng)) for _ in range(NEG_HISTORIES)]
    Xtr = np.concatenate([target_feats[:cut]] + [f[:cut] for f in negs])
    ytr = np.r_[np.ones(cut), np.zeros(cut * NEG_HISTORIES)].astype(np.float32)
    wtr = np.r_[np.full(cut, NEG_HISTORIES), np.ones(cut * NEG_HISTORIES)]
    mu, sd = Xtr.mean(0), Xtr.std(0) + 1e-6
    params = _train_mlp((Xtr - mu) / sd, ytr, wtr, rng)
    fresh = features(simulate(n, rng))
    Xte = np.concatenate([target_feats[cut:], fresh[cut:]])
    yte = np.r_[np.ones(len(target_feats) - cut), np.zeros(len(fresh) - cut)]
    s = _predict(params, (Xte - mu) / sd)
    return _auc(s, yte), float(((s > 0) == (yte == 1)).mean())


def _analyse(real, n, simulate, features, flawed, reps, rng, control_what, runs=2) -> dict:
    f_real = features(real)
    # average a few trainings on the real history, and do exactly the same for every null history
    def score(feats):
        r = [_one_run(feats, n, simulate, features, rng) for _ in range(runs)]
        return float(np.mean([a for a, _ in r])), float(np.mean([c for _, c in r]))
    auc, acc = score(f_real)
    null = np.array([score(features(simulate(n, rng)))[0] for _ in range(reps)])
    c_auc, c_acc = score(features(flawed(n, rng)))
    h, e = np.histogram(np.r_[null, auc, c_auc], bins=40)
    hn, _ = np.histogram(null, bins=e)
    return {
        "auc": auc, "accuracy": acc, "p": emp_p(auc, null), "reps": reps,
        "null": {"counts": hn.tolist(), "edges": e.tolist()},
        "null_mean": float(null.mean()), "null_hi": float(np.quantile(null, 0.95)),
        "n_train": int(len(f_real) * TRAIN_FRAC), "n_test": int(len(f_real) - int(len(f_real) * TRAIN_FRAC)),
        "n_features": int(f_real.shape[1]),
        "control": {"what": control_what, "auc": c_auc, "accuracy": c_acc, "p": emp_p(c_auc, null)},
    }


def analyse_toto(draws: list[dict], reps: int = 200) -> dict:
    rng = np.random.default_rng(SEED + 3)
    main = toto_main(draws)
    return _analyse(main, len(main), simulate_toto_main, toto_features, flawed_toto, reps, rng,
                    "half of the draws carry over one extra number from the draw before", runs=4)


def analyse_fourd(draws: list[dict], reps: int = 200) -> dict:
    rng = np.random.default_rng(SEED + 4)
    nums = fourd_matrix(draws)
    return _analyse(nums, len(nums), simulate_fourd, fourd_features, flawed_fourd, reps, rng,
                    "20% of 1st prizes copy the last digit of the previous 1st prize")
