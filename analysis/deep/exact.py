"""Lottery-exact tests that go beyond single-number frequencies.

A generator can pass every frequency test and still fail on combinations, so these look at pairs,
triples, the order statistics of a draw and carry-over between draws. Numbers are drawn without
replacement, so the null distributions come from the hypergeometric model or from simulated fair
histories of the same length (never from a plain chi-square table that assumes independent balls).

References: Genest, Lockhart & Stephens (2002), chi-square tests for lotto pairs and larger subsets;
Coronel-Brizio & Hernandez-Montoya (2008), auditing lotto k/N games with order-statistic means and covariances.
"""
from __future__ import annotations

from itertools import combinations
from math import comb

import numpy as np
from scipy import stats as sps

from .common import (SEED, TOTO_K, TOTO_N, digits_of, emp_p, finish, fourd_all, fourd_top3, simulate_toto_main, test,
                     toto_indicator, toto_main)

_TRI = np.array(list(combinations(range(TOTO_K), 3)))          # 20 triples of positions
N_PAIRS, N_TRIPLES = comb(TOTO_N, 2), comb(TOTO_N, 3)


def _order_stat_model():
    """Mean vector and covariance matrix of the sorted numbers of a fair 6/49 draw."""
    i = np.arange(1, TOTO_K + 1)
    mu = i * (TOTO_N + 1) / (TOTO_K + 1)
    a, b = np.minimum.outer(i, i), np.maximum.outer(i, i)
    cov = a * (TOTO_K + 1 - b) * (TOTO_N + 1) * (TOTO_N - TOTO_K) / ((TOTO_K + 1) ** 2 * (TOTO_K + 2))
    return mu, np.linalg.inv(cov)


def _toto_stats(main: np.ndarray) -> dict:
    n = len(main)
    ind = toto_indicator(main).astype(np.float32)
    pairs = ind.T @ ind
    pc = pairs[np.triu_indices(TOTO_N, 1)]
    e2 = n * comb(TOTO_K, 2) / N_PAIRS
    m0 = main - 1
    tri = (m0[:, _TRI[:, 0]] * TOTO_N + m0[:, _TRI[:, 1]]) * TOTO_N + m0[:, _TRI[:, 2]]
    tc = np.bincount(tri.ravel(), minlength=TOTO_N ** 3)
    tc = tc[tc > 0]
    e3 = n * comb(TOTO_K, 3) / N_TRIPLES
    mu, icov = _order_stat_model()
    dev = main.mean(0) - mu
    overlap = (ind[1:] * ind[:-1]).sum(1).astype(int)
    return {
        "pair_chi2": float(((pc - e2) ** 2 / e2).sum()),
        "triple_chi2": float((tc.astype(float) ** 2).sum() / e3 - 2 * tc.sum() + N_TRIPLES * e3),
        "triple_max": int(tc.max()),
        "order_t2": float(n * dev @ icov @ dev),
        "overlap": np.bincount(np.minimum(overlap, 3), minlength=4),
        "consecutive": int((np.diff(main, axis=1) == 1).any(1).sum()),
        "order_mean": main.mean(0),
    }


def analyse_toto(draws: list[dict], sims: int = 2000) -> dict:
    rng = np.random.default_rng(SEED + 1)
    main = toto_main(draws)
    n = len(main)
    obs = _toto_stats(main)
    keys = ["pair_chi2", "triple_chi2", "triple_max", "order_t2"]
    null = {k: np.empty(sims) for k in keys}
    for s in range(sims):
        st = _toto_stats(simulate_toto_main(n, rng))
        for k in keys:
            null[k][s] = st[k]

    add = np.bincount([d["additional"] for d in draws], minlength=50)[1:]
    add_chi = float(((add - n / TOTO_N) ** 2 / (n / TOTO_N)).sum())

    pmf = sps.hypergeom.pmf(np.arange(7), TOTO_N, TOTO_K, TOTO_K)
    oe = (n - 1) * np.array([pmf[0], pmf[1], pmf[2], pmf[3:].sum()])
    ov_chi = float(((obs["overlap"] - oe) ** 2 / oe).sum())

    p_consec = 1 - comb(TOTO_N - TOTO_K + 1, TOTO_K) / comb(TOTO_N, TOTO_K)
    mu, _ = _order_stat_model()

    tests = finish([
        test("pair_chi2", "All 1,176 pairs (chi-square)", "Is every pair of numbers drawn together equally often?",
             obs["pair_chi2"], emp_p(obs["pair_chi2"], null["pair_chi2"])),
        test("triple_chi2", "All 18,424 triples (chi-square)", "Is every trio of numbers drawn together equally often?",
             obs["triple_chi2"], emp_p(obs["triple_chi2"], null["triple_chi2"])),
        test("triple_max", "Most repeated triple", "Has any trio come up together more often than chance allows?",
             obs["triple_max"], emp_p(obs["triple_max"], null["triple_max"])),
        test("order_t2", "Order statistics (means and covariances)",
             "Do the smallest, 2nd smallest ... largest numbers of a draw sit where the model says?",
             obs["order_t2"], emp_p(obs["order_t2"], null["order_t2"])),
        test("additional", "Additional number frequency", "Is the additional number equally likely to be any of the 49?",
             add_chi, sps.chi2.sf(add_chi, TOTO_N - 1)),
        test("overlap", "Numbers repeated from the previous draw", "Does the count of numbers carried over from the last draw follow the hypergeometric model?",
             ov_chi, sps.chi2.sf(ov_chi, 3)),
        test("consecutive", "Draws with consecutive numbers", f"Do about {p_consec:.1%} of draws contain two neighbouring numbers, as they should?",
             obs["consecutive"], sps.binomtest(obs["consecutive"], n, p_consec).pvalue),
    ])
    hist = lambda v: dict(zip(("counts", "edges"), (x.tolist() for x in np.histogram(v, bins=40))))
    return {
        "tests": tests, "sims": sims,
        "null": {k: hist(null[k]) for k in keys},
        "order": {"observed": obs["order_mean"].tolist(), "expected": mu.tolist()},
        "overlap": {"observed": obs["overlap"].tolist(), "expected": oe.tolist(), "labels": ["0", "1", "2", "3+"]},
        "consecutive": {"observed": obs["consecutive"], "expected": n * p_consec},
    }


def analyse_fourd(draws: list[dict], sims: int = 2000) -> dict:
    rng = np.random.default_rng(SEED + 2)
    allnums = fourd_all(draws)
    n = len(allnums)
    dig = digits_of(allnums.ravel())
    M = len(dig)

    # independence of every pair of digit positions (10 x 10 tables, 81 df each)
    pair_rows = []
    for a, b in combinations(range(4), 2):
        tab = np.bincount(dig[:, a] * 10 + dig[:, b], minlength=100).reshape(10, 10).astype(float)
        e = np.outer(tab.sum(1), tab.sum(0)) / M
        chi = float(((tab - e) ** 2 / e).sum())
        pair_rows.append({"a": a + 1, "b": b + 1, "chi2": chi, "p": float(sps.chi2.sf(chi, 81))})
    worst = min(pair_rows, key=lambda r: r["p"])

    # all 10,000 numbers equally likely? counts are sparse (about 9.6 each), so use a simulated null
    counts = np.bincount(allnums.ravel(), minlength=10000)
    e = M / 10000
    full_chi = float(((counts - e) ** 2 / e).sum())
    null_full = np.array([((np.bincount(rng.integers(0, 10000, M), minlength=10000) - e) ** 2 / e).sum() for _ in range(sims)])

    # top three prizes in 100 blocks of 100 numbers
    top3 = fourd_top3(draws)
    blk = np.bincount(top3.ravel() // 100, minlength=100)
    eb = top3.size / 100
    blk_chi = float(((blk - eb) ** 2 / eb).sum())

    # the same number twice among a draw's 23: happens by chance when digits are drawn independently
    dup = int(sum(len(set(r.tolist())) < 23 for r in allnums))
    p_dup = 1 - np.prod(1 - np.arange(23) / 10000)

    # is a number that just won more or less likely to win again in the next draw?
    sets = [set(r.tolist()) for r in allnums]
    carry = int(sum(len(sets[i] & sets[i - 1]) for i in range(1, n)))
    e_carry = (n - 1) * 23 * 23 / 10000

    tests = finish([
        test("pos_pairs", "Independence between digit positions",
             "Does knowing one digit of a winning number tell you anything about another digit?",
             worst["chi2"], min(1.0, worst["p"] * len(pair_rows)),
             note=f"strongest of 6 position pairs (positions {worst['a']} and {worst['b']}), Bonferroni-corrected"),
        test("full", "All 10,000 numbers (chi-square)", "Is every number from 0000 to 9999 equally likely to win a prize?",
             full_chi, emp_p(full_chi, null_full)),
        test("top3_blocks", "Top 3 prizes across 100 number blocks", "Do the 1st/2nd/3rd prizes fall evenly across 0000-9999?",
             blk_chi, sps.chi2.sf(blk_chi, 99)),
        test("dup_in_draw", "Same number twice in one draw", f"Do about {p_dup:.1%} of draws repeat a number among their 23, as independent digits would?",
             dup, sps.binomtest(dup, n, p_dup).pvalue),
        test("carry", "Numbers winning again next draw", "Is a number that just won more or less likely to win in the following draw?",
             carry, 2 * min(sps.poisson.cdf(carry, e_carry), sps.poisson.sf(carry - 1, e_carry))),
    ])
    hist = lambda v: dict(zip(("counts", "edges"), (x.tolist() for x in np.histogram(v, bins=40))))
    return {
        "tests": tests, "sims": sims, "null": {"full": hist(null_full)},
        "pos_pairs": pair_rows,
        "dup": {"observed": dup, "expected": n * p_dup}, "carry": {"observed": carry, "expected": e_carry},
        "blocks": {"observed": blk.tolist(), "expected": eb},
    }
