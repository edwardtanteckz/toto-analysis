"""NIST SP 800-22 style tests on a bitstream that is exactly uniform when the draws are fair.

Turning draws into bits without adding bias:
  TOTO  each draw is one of C(49,6) = 13,983,816 equally likely sets. Its rank is uniform, so ranks
        below 2^23 give 23 fair bits (about 60% of draws). The additional number is uniform over the
        43 numbers left; positions below 32 give 5 more bits.
  4D    1st/2nd/3rd prize are uniform on 0000-9999; numbers below 8192 give 13 fair bits each.
        Starter and consolation numbers are published in ascending order, so their order carries no
        draw information and they are left out.

p-values use the reference distributions in NIST SP 800-22 Rev 1a. Tests whose minimum length is not
met are skipped rather than run outside their valid range.
"""
from __future__ import annotations

import lzma
import zlib

import numpy as np
from scipy.special import erfc, gammaincc
from scipy.stats import norm

from .common import (SEED, emp_p, finish, fourd_top3, test, toto_main, toto_rank)


# ---------------------------------------------------------------- encoding
def _to_bits(values: np.ndarray, width: int) -> np.ndarray:
    shifts = np.arange(width - 1, -1, -1)
    return ((values[:, None] >> shifts) & 1).astype(np.uint8)


def toto_bits(draws: list[dict]) -> np.ndarray:
    main = toto_main(draws)
    rank = toto_rank(main)
    add = np.array([d["additional"] for d in draws], dtype=np.int64)
    add_pos = add - 1 - (main < add[:, None]).sum(1)          # 0..42 among the numbers not drawn
    out = []
    for r, a in zip(rank, add_pos):
        if r < 1 << 23:
            out.append(_to_bits(np.array([r]), 23)[0])
        if a < 32:
            out.append(_to_bits(np.array([a]), 5)[0])
    return np.concatenate(out) if out else np.zeros(0, np.uint8)


def fourd_bits(draws: list[dict]) -> np.ndarray:
    flat = fourd_top3(draws).ravel()
    return _to_bits(flat[flat < 8192], 13).ravel()


# ---------------------------------------------------------------- NIST tests (each returns (stat, p) or None)
def monobit(b):
    n = len(b)
    s = abs(2.0 * b.sum() - n) / np.sqrt(n)
    return s, erfc(s / np.sqrt(2))


def block_frequency(b, M=128):
    N = len(b) // M
    if N < 10:
        return None
    pi = b[: N * M].reshape(N, M).mean(1)
    chi = 4.0 * M * ((pi - 0.5) ** 2).sum()
    return chi, gammaincc(N / 2, chi / 2)


def runs(b):
    n = len(b)
    pi = b.mean()
    if abs(pi - 0.5) >= 2 / np.sqrt(n):
        return float("nan"), 0.0
    v = 1 + np.count_nonzero(b[1:] != b[:-1])
    return v, erfc(abs(v - 2 * n * pi * (1 - pi)) / (2 * np.sqrt(2 * n) * pi * (1 - pi)))


def _longest_run(row):
    best = cur = 0
    for x in row:
        cur = cur + 1 if x else 0
        if cur > best:
            best = cur
    return best


def longest_run(b):
    n = len(b)
    if n >= 750_000:
        M, lo, probs = 10_000, 10, [0.0882, 0.2092, 0.2483, 0.1933, 0.1208, 0.0675, 0.0727]
    elif n >= 6272:
        M, lo, probs = 128, 4, [0.1174, 0.2430, 0.2493, 0.1752, 0.1027, 0.1124]
    elif n >= 128:
        M, lo, probs = 8, 1, [0.2148, 0.3672, 0.2305, 0.1875]
    else:
        return None
    N = len(b) // M
    longest = np.array([_longest_run(r) for r in b[: N * M].reshape(N, M)])
    K = len(probs) - 1
    v = np.bincount(np.clip(longest, lo, lo + K) - lo, minlength=K + 1)
    e = N * np.array(probs)
    chi = ((v - e) ** 2 / e).sum()
    return chi, gammaincc(K / 2, chi / 2)


def spectral(b):
    n = len(b)
    if n < 1000:
        return None
    mod = np.abs(np.fft.rfft(2.0 * b - 1))[: n // 2]
    T = np.sqrt(np.log(1 / 0.05) * n)
    n0, n1 = 0.95 * n / 2, np.count_nonzero(mod < T)
    d = (n1 - n0) / np.sqrt(n * 0.95 * 0.05 / 4)
    return d, erfc(abs(d) / np.sqrt(2))


def _psi2(b, m):
    if m <= 0:
        return 0.0
    n = len(b)
    ext = np.concatenate([b, b[: m - 1]]).astype(np.int64)
    idx = np.zeros(n, dtype=np.int64)
    for j in range(m):
        idx = (idx << 1) | ext[j: j + n]
    counts = np.bincount(idx, minlength=1 << m).astype(float)
    return (counts ** 2).sum() * (1 << m) / n - n


def serial(b, m=None):
    n = len(b)
    m = m or max(2, min(8, int(np.log2(n)) - 3))
    d1 = _psi2(b, m) - _psi2(b, m - 1)
    d2 = _psi2(b, m) - 2 * _psi2(b, m - 1) + _psi2(b, m - 2)
    p1, p2 = gammaincc(2 ** (m - 2), d1 / 2), gammaincc(2 ** (m - 3), d2 / 2)
    return d1, min(1.0, 2 * min(p1, p2))          # two p-values, Bonferroni-combined


def approx_entropy(b, m=None):
    n = len(b)
    m = m or max(2, min(8, int(np.log2(n)) - 6))

    def phi(mm):
        ext = np.concatenate([b, b[: mm - 1]]).astype(np.int64)
        idx = np.zeros(n, dtype=np.int64)
        for j in range(mm):
            idx = (idx << 1) | ext[j: j + n]
        c = np.bincount(idx, minlength=1 << mm) / n
        c = c[c > 0]
        return (c * np.log(c)).sum()

    apen = phi(m) - phi(m + 1)
    chi = 2 * n * (np.log(2) - apen)
    return chi, gammaincc(2 ** (m - 1), chi / 2)


def cusum(b):
    n = len(b)
    z = np.abs(np.cumsum(2 * b.astype(np.int64) - 1)).max()
    if z == 0:
        return 0.0, 1.0
    rn = np.sqrt(n)
    k1 = np.arange(int(np.floor((-n / z + 1) / 4)), int(np.floor((n / z - 1) / 4)) + 1)
    k2 = np.arange(int(np.floor((-n / z - 3) / 4)), int(np.floor((n / z - 1) / 4)) + 1)
    p = 1 - (norm.cdf((4 * k1 + 1) * z / rn) - norm.cdf((4 * k1 - 1) * z / rn)).sum() \
          + (norm.cdf((4 * k2 + 3) * z / rn) - norm.cdf((4 * k2 + 1) * z / rn)).sum()
    return z, float(np.clip(p, 0, 1))


def berlekamp_massey(s: np.ndarray) -> int:
    """Length of the shortest linear feedback shift register that reproduces the bits."""
    n = len(s)
    c = np.zeros(n + 1, np.uint8)
    bb = np.zeros(n + 1, np.uint8)
    c[0] = bb[0] = 1
    L, m = 0, -1
    for i in range(n):
        d = int(s[i])
        if L:
            d ^= int(np.bitwise_and(c[1: L + 1], s[i - L: i][::-1]).sum() & 1)
        if d:
            t = c.copy()
            shift = i - m
            c[shift:] ^= bb[: n + 1 - shift]
            if L <= i / 2:
                L, m, bb = i + 1 - L, i, t
    return L


def linear_complexity(b, M=500):
    N = len(b) // M
    if N < 100:
        return None
    mu = M / 2 + (9 + (-1) ** (M + 1)) / 36 - (M / 3 + 2 / 9) / 2 ** M
    T = np.array([(-1) ** M * (berlekamp_massey(blk) - mu) + 2 / 9 for blk in b[: N * M].reshape(N, M)])
    v = np.bincount(np.digitize(T, [-2.5, -1.5, -0.5, 0.5, 1.5, 2.5], right=True), minlength=7)
    e = N * np.array([0.010417, 0.03125, 0.125, 0.5, 0.25, 0.0625, 0.020833])
    chi = ((v - e) ** 2 / e).sum()
    return chi, gammaincc(3, chi / 2)


def compression(b, rng, sims=200):
    """Random bits do not compress. Compare the compressed size with fair streams of the same length."""
    def size(bits):
        raw = np.packbits(bits).tobytes()
        return min(len(zlib.compress(raw, 9)), len(lzma.compress(raw, preset=6)))
    obs = size(b)
    null = np.array([size(rng.integers(0, 2, len(b), dtype=np.uint8)) for _ in range(sims)])
    return obs / (len(b) / 8), emp_p(obs, null, "less")


SUITE = [
    ("monobit", "Frequency (monobit)", "Are there as many 1s as 0s?", monobit),
    ("block", "Frequency within blocks", "Is the 1/0 balance even inside every 128-bit block?", block_frequency),
    ("runs", "Runs", "Do the bits switch between 0 and 1 as often as they should?", runs),
    ("longest", "Longest run of ones", "Is the longest streak of 1s in each block the right length?", longest_run),
    ("spectral", "Spectral (Fourier)", "Is there a repeating, periodic pattern in the bits?", spectral),
    ("serial", "Serial (overlapping patterns)", "Does every short bit pattern occur equally often?", serial),
    ("apen", "Approximate entropy", "Are longer patterns as unpredictable as shorter ones?", approx_entropy),
    ("cusum", "Cumulative sums", "Does the running total of +1/-1 wander too far from zero?", cusum),
    ("lincomp", "Linear complexity", "Could a short shift register (a simple software generator) produce these bits?", linear_complexity),
]


def run_suite(b: np.ndarray, rng) -> list[dict]:
    tests = []
    for id_, name, q, fn in SUITE:
        r = fn(b) if len(b) >= 100 else None
        tests.append(test(id_, name, q, *(r if r else (None, None)), note="" if r else "needs a longer bitstream"))
    r = compression(b, rng) if len(b) >= 800 else None
    tests.append(test("compress", "Compression", "Can zlib or LZMA squeeze the bits smaller than fair bits?",
                      *(r if r else (None, None)), note="stat = compressed size / raw size"))
    return tests


def flawed_bits(n: int, rng) -> np.ndarray:
    """Positive control: each bit repeats the previous one 53% of the time (a 3-point stickiness)."""
    flips = rng.random(n) >= 0.53
    return (np.cumsum(flips) & 1).astype(np.uint8)


def analyse(game: str, draws: list[dict]) -> dict:
    rng = np.random.default_rng(SEED)
    b = toto_bits(draws) if game == "toto" else fourd_bits(draws)
    tests = finish(run_suite(b, rng))
    control = finish(run_suite(flawed_bits(len(b), rng), rng))
    # running balance of ones, for the chart
    step = max(1, len(b) // 400)
    walk = np.cumsum(2 * b.astype(np.int64) - 1)
    idx = np.arange(step - 1, len(b), step)
    return {
        "n_bits": int(len(b)), "ones": float(b.mean()) if len(b) else None,
        "tests": tests,
        "walk": {"x": idx.tolist(), "y": walk[idx].tolist(), "band": [float(1.96 * np.sqrt(i + 1)) for i in idx]},
        "control": {"what": "each bit repeats the one before it 53% of the time instead of 50%",
                    "flagged": int(sum(t["ok"] is False for t in control)),
                    "ran": int(sum(t["ok"] is not None for t in control)),
                    "caught_by": [t["name"] for t in control if t["ok"] is False]},
    }
