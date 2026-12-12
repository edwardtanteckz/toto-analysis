"""Environments: each draw is one decision. The state is built only from draws before it, the action
is a ticket, and the reward is that ticket's real Singapore Pools payout minus the $1 stake.

Both games are contextual bandits: the agent's ticket cannot change future draws, so every episode is a
single step and there is no discounting.

    TOTO  action = 6 distinct numbers out of 49; payout = the draw's actual share amount for the prize
          group the ticket reaches (Group 1 when nobody won it: the draw's Group 1 prize).
    4D    action = one 4-digit number; payout = Big-bet prize for every winning slot it matches.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from math import comb

import numpy as np

from analysis.picks import FOURD_BIG
from analysis.stats import TOTO_49_FIRST_DRAW

TRAIN_END = "2022-12-31"   # train: everything up to here (after the warm-up)
VAL_END = "2024-12-31"     # validation 2023-2024: PBT fitness; test 2025+ held out until the end
WARMUP = 200               # first draws only feed the history features
TOTO_WINDOWS = (5, 10, 25, 50, 100, 200)
FOURD_WINDOWS = (1, 5, 10, 25, 50, 100, 250)
FOURD_CATS = ("first", "second", "third", "starter", "consolation")


@dataclass
class GameData:
    game: str
    dates: list[str]            # per draw
    draw_no: list[int]
    feats: np.ndarray           # (T, n_items, n_feat) state before each draw (index T-1+1 = next draw)
    next_feats: np.ndarray      # (n_items, n_feat) state for the upcoming draw
    split: dict[str, np.ndarray]  # indices of train / val / test draws
    n_items: int                # TOTO 49 numbers, 4D 40 (position, digit) cells
    # TOTO
    win: np.ndarray | None = None      # (T, 49) bool main numbers
    add: np.ndarray | None = None      # (T,) additional number (0-based)
    shares: np.ndarray | None = None   # (T, 8) payout per group 1..7 (index 0 unused)
    # 4D
    winners: np.ndarray | None = None  # (T, 23) winning numbers as ints
    prizes: np.ndarray | None = None   # (T, 23) Big-bet prize of each slot

    @property
    def feature_names(self) -> list[str]:
        if self.game == "toto":
            return ([f"freq_last_{w}" for w in TOTO_WINDOWS] + ["freq_all_time", "log_gap", "in_last_draw",
                    "additional_last_draw", "odd", "position_1_49"])
        return ([f"freq_last_{w}" for w in FOURD_WINDOWS] + ["top3_freq_last_10", "top3_freq_last_50", "freq_all_time"])


def _splits(dates: list[str]) -> dict[str, np.ndarray]:
    idx = np.arange(len(dates))
    d = np.array(dates)
    return {"train": idx[(idx >= WARMUP) & (d <= TRAIN_END)],
            "val": idx[(d > TRAIN_END) & (d <= VAL_END)],
            "test": idx[d > VAL_END]}


def _window_counts(ind: np.ndarray, w: int) -> np.ndarray:
    """ind (T, K) counts per draw -> (T, K) sum over the w draws BEFORE each draw (state excludes the draw)."""
    c = np.cumsum(np.vstack([np.zeros((1, ind.shape[1])), ind]), axis=0)   # c[t] = sum of draws < t
    t = np.arange(ind.shape[0] + 1)
    return c - c[np.maximum(t - w, 0)]                                     # (T+1, K): row T = upcoming draw


# ---------------------------------------------------------------- TOTO
def load_toto(conn: sqlite3.Connection) -> GameData:
    rows = conn.execute("SELECT draw_no, draw_date, n1,n2,n3,n4,n5,n6, additional, group1_prize FROM toto_draws "
                        "WHERE draw_no >= ? ORDER BY draw_no", (TOTO_49_FIRST_DRAW,)).fetchall()
    T = len(rows)
    win = np.zeros((T, 49), bool)
    add = np.zeros(T, int)
    for i, r in enumerate(rows):
        win[i, [r[f"n{k}"] - 1 for k in range(1, 7)]] = True
        add[i] = r["additional"] - 1
    pos = {r["draw_no"]: i for i, r in enumerate(rows)}
    shares = np.full((T, 8), np.nan)
    for r in conn.execute("SELECT draw_no, prize_group, share_amount FROM toto_prizes WHERE draw_no >= ?", (TOTO_49_FIRST_DRAW,)):
        if r["draw_no"] in pos:
            shares[pos[r["draw_no"]], r["prize_group"]] = r["share_amount"] if r["share_amount"] is not None else np.nan
    # nobody won Group 1: a winning ticket would have taken the whole Group 1 prize; Group 2: typical share
    g1 = np.array([r["group1_prize"] or np.nan for r in rows], float)
    shares[:, 1] = np.where(np.isnan(shares[:, 1]), g1, shares[:, 1])
    shares[:, 2] = np.where(np.isnan(shares[:, 2]), np.nanmedian(shares[:, 2]), shares[:, 2])
    for g in range(3, 8):
        shares[:, g] = np.where(np.isnan(shares[:, g]), np.nanmedian(shares[:, g]), shares[:, g])
    shares[:, 1] = np.where(np.isnan(shares[:, 1]), np.nanmedian(shares[:, 1]), shares[:, 1])
    shares[:, 0] = 0

    # features (computed for T+1 states: row T is the upcoming draw)
    w = win.astype(float)
    addind = np.zeros((T, 49)); addind[np.arange(T), add] = 1
    exp_per_draw = 6 / 49
    f = []
    for wd in TOTO_WINDOWS:
        n = np.minimum(np.arange(T + 1), wd)[:, None]
        f.append(np.where(n > 0, _window_counts(w, wd) / np.maximum(n * exp_per_draw, 1e-9) - 1, 0))
    n_all = np.arange(T + 1)[:, None]
    f.append(np.where(n_all > 0, _window_counts(w, T + 1) / np.maximum(n_all * exp_per_draw, 1e-9) - 1, 0))
    last_seen = np.full(49, -1)
    gaps = np.zeros((T + 1, 49))
    for t in range(T + 1):
        gaps[t] = np.where(last_seen >= 0, t - last_seen, t + 1)
        if t < T:
            last_seen[win[t]] = t
    f.append(np.log1p(gaps) / 5)
    f.append(np.vstack([np.zeros((1, 49)), w]))
    f.append(np.vstack([np.zeros((1, 49)), addind]))
    nums = np.arange(1, 50)
    f.append(np.broadcast_to((nums % 2)[None, :], (T + 1, 49)).astype(float))
    f.append(np.broadcast_to(((nums - 25) / 24)[None, :], (T + 1, 49)))
    feats = np.stack(f, axis=-1).astype(np.float32)
    dates = [r["draw_date"] for r in rows]
    return GameData("toto", dates, [r["draw_no"] for r in rows], feats[:T], feats[T], _splits(dates), 49,
                    win=win, add=add, shares=shares.astype(np.float64))


# probability of each (main matches, additional) outcome for a uniformly random ticket
def toto_group(k: np.ndarray, a: np.ndarray) -> np.ndarray:
    """Prize group (0 = none) from main numbers matched k and whether the additional was matched a."""
    g = np.zeros_like(k)
    g = np.where(k == 6, 1, g)
    g = np.where((k == 5) & a, 2, g)
    g = np.where((k == 5) & ~a, 3, g)
    g = np.where((k == 4) & a, 4, g)
    g = np.where((k == 4) & ~a, 5, g)
    g = np.where((k == 3) & a, 6, g)
    g = np.where((k == 3) & ~a, 7, g)
    return g


TOTO_GROUP_P = np.zeros(8)
for _k in range(7):
    for _a in (0, 1):
        if _k + _a > 6:
            continue
        _p = comb(6, _k) * comb(1, _a) * comb(42, 6 - _k - _a) / comb(49, 6)
        TOTO_GROUP_P[int(toto_group(np.array(_k), np.array(bool(_a))))] += _p


def toto_random_payout(D: GameData, idx: np.ndarray) -> np.ndarray:
    """Exact expected payout of a uniformly random ticket for each draw."""
    return (D.shares[idx][:, 1:] * TOTO_GROUP_P[1:]).sum(1)


# ---------------------------------------------------------------- 4D
def load_fourd(conn: sqlite3.Connection) -> GameData:
    draws = conn.execute("SELECT draw_no, draw_date FROM fourd_draws ORDER BY draw_no").fetchall()
    T = len(draws)
    pos = {r["draw_no"]: i for i, r in enumerate(draws)}
    winners = np.full((T, 23), -1, int)
    prizes = np.zeros((T, 23))
    fill = np.zeros(T, int)
    for r in conn.execute("SELECT draw_no, category, number FROM fourd_numbers ORDER BY draw_no, category, position"):
        i = pos[r["draw_no"]]
        if fill[i] < 23:
            winners[i, fill[i]] = int(r["number"])
            prizes[i, fill[i]] = FOURD_BIG.get(r["category"], 0)
            fill[i] += 1
    top3 = prizes >= FOURD_BIG["third"]
    # (position, digit) indicator counts per draw: all 23 numbers, and the top-3 prizes only
    valid = winners >= 0
    allc = np.zeros((T, 4, 10))
    topc = np.zeros((T, 4, 10))
    for p in range(4):
        dig = (winners // 10 ** (3 - p)) % 10
        for d in range(10):
            allc[:, p, d] = ((dig == d) & valid).sum(1)
            topc[:, p, d] = ((dig == d) & valid & top3).sum(1)
    allc, topc = allc.reshape(T, 40), topc.reshape(T, 40)
    f = []
    for wd in FOURD_WINDOWS:
        n = np.minimum(np.arange(T + 1), wd)[:, None]
        f.append(np.where(n > 0, _window_counts(allc, wd) / np.maximum(n * 2.3, 1e-9) - 1, 0))
    for wd in (10, 50):
        n = np.minimum(np.arange(T + 1), wd)[:, None]
        f.append(np.where(n > 0, _window_counts(topc, wd) / np.maximum(n * 0.3, 1e-9) - 1, 0))
    n_all = np.arange(T + 1)[:, None]
    f.append(np.where(n_all > 0, _window_counts(allc, T + 1) / np.maximum(n_all * 2.3, 1e-9) - 1, 0))
    feats = np.stack(f, axis=-1).astype(np.float32)
    dates = [r["draw_date"] for r in draws]
    return GameData("fourd", dates, [r["draw_no"] for r in draws], feats[:T], feats[T], _splits(dates), 40,
                    winners=winners, prizes=prizes)


def fourd_random_payout(D: GameData, idx: np.ndarray) -> np.ndarray:
    """Exact expected payout of a uniformly random 4D number for each draw."""
    return D.prizes[idx].sum(1) / 10_000


def load(conn: sqlite3.Connection, game: str) -> GameData:
    return load_toto(conn) if game == "toto" else load_fourd(conn)


def toto_rare_sets(D: GameData, idx: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Every ticket that reaches Groups 1-4 for each draw: (len(idx), 889, 6) item indices, and their group (889,).
    G1 = the 6 winners; G2 = 5 winners + additional (6); G3 = 5 winners + any other (6x42); G4 = 4 winners +
    additional + any other (15x42). Their chance under the policy is computed exactly (see agent.toto_set_prob)."""
    from itertools import combinations
    out = np.zeros((len(idx), 889, 6), np.int64)
    groups = None
    for n, t in enumerate(idx):
        w6 = np.flatnonzero(D.win[t]).tolist()
        a = int(D.add[t])
        others = [i for i in range(49) if i not in w6 and i != a]
        sets, gs = [w6], [1]
        for c5 in combinations(w6, 5):
            sets.append(list(c5) + [a]); gs.append(2)
        for c5 in combinations(w6, 5):
            for x in others:
                sets.append(list(c5) + [x]); gs.append(3)
        for c4 in combinations(w6, 4):
            for x in others:
                sets.append(list(c4) + [a, x]); gs.append(4)
        out[n] = sets
        groups = np.array(gs)
    return out, groups
