"""Winner counts: the expected counts are exact, honest counts stay inside the range, and a planted fault is caught."""
from __future__ import annotations

from itertools import combinations
from math import comb

import numpy as np
import pytest

import trust_pages
from analysis import winners


def fake_draws(n=500, seed=3):
    """Draws with winner counts made by the model itself: popular numbers, a shared wobble per draw, and chance."""
    rng = np.random.default_rng(seed)
    weights = np.exp(rng.normal(0, 0.25, 49))
    picked = np.array([rng.permutation(49)[:7] for _ in range(n)])
    ratio = 0.7 + 0.3 * winners.win_ratio(weights, picked[:, :6], picked[:, 6])
    out = []
    for i in range(n):
        sold = float(np.exp(rng.normal(15.9, 0.25)))
        wobble = rng.normal(0, 0.03)
        shares = {g: int(rng.poisson(sold * winners.COMBOS[g] / winners.SETS * ratio[i, j] * np.exp(wobble + rng.normal(0, 0.01))))
                  for j, g in enumerate(winners.GROUPS)}
        pool = sold * winners.POOL_OF_SALES
        amounts = {g: pool * winners.POOL_SHARE[g] / shares[g] if g in winners.POOL_SHARE else 1 for g in shares}
        out.append({"no": 3000 + i, "date": f"{2015 + i // 104}-01-01", "nums": sorted(int(x) + 1 for x in picked[i, :6]),
                    "add": int(picked[i, 6]) + 1, "shares": {1: 0, 2: 1, **shares}, "amounts": {1: 0, 2: 1, **amounts}})
    return out


@pytest.fixture(scope="module")
def honest():
    return winners.Check(fake_draws())


def test_combinations_match_the_odds_page():
    assert winners.COMBOS == trust_pages.toto_group_combos()
    assert (winners.COMBOS[5], winners.COMBOS[6], winners.COMBOS[7]) == (12915, 17220, 229600)


def test_equal_weights_give_the_plain_odds():
    r = winners.win_ratio(np.full(49, 1.7), np.array([[0, 5, 9, 20, 33, 48]]), np.array([2]))
    assert r == pytest.approx(np.ones((1, 5)))


def test_expected_winners_are_exact():
    """Against counting every possible set, with only 12 numbers in play."""
    weights = np.full(49, 1e-9)
    weights[:12] = [1, 2, 0.5, 1.5, 3, 0.7, 1.1, 0.4, 2.2, 0.9, 1.3, 0.6]
    main, add = {0, 2, 4, 6, 8, 10}, 11
    won, every = dict.fromkeys(winners.GROUPS, 0.0), 0.0
    for s in combinations(range(12), 6):
        w = float(np.prod(weights[list(s)]))
        every += w
        g = {(5, False): 3, (4, True): 4, (4, False): 5, (3, True): 6, (3, False): 7}.get((len(main & set(s)), add in s))
        if g:
            won[g] += w
    got = winners.win_ratio(weights, np.array([sorted(main)]), np.array([add]))[0]
    want = [won[g] / every * comb(49, 6) / winners.COMBOS[g] for g in winners.GROUPS]
    assert got == pytest.approx(want, rel=1e-4)


def test_sales_come_from_the_prize_pool():
    d = fake_draws(1)[0]
    pool = d["shares"][3] * d["amounts"][3] / 0.055
    assert winners.sets_sold(d) == pytest.approx(pool / 0.54)


def test_honest_draws_stay_inside_the_range(honest):
    assert honest.held_out().min() > 0.94                  # a range set on 250 draws, tried on the other 250
    assert honest.level == pytest.approx(1, abs=0.03)


@pytest.mark.parametrize("column,group", list(enumerate(winners.GROUPS)))
def test_planted_shortfall_is_caught_at_the_stated_size(honest, column, group):
    size = honest.caught(column)
    assert 0 < size < 0.6, group
    assert honest.flagged_with(column, size) >= 0.9
    assert honest.flagged_with(column, 0.0) < 0.05
    if size > 0.02:
        assert honest.flagged_with(column, size / 3) < 0.9


def test_a_missing_quarter_in_the_last_draw_is_flagged():
    draws = fake_draws()
    before = {g["group"]: g["ok"] for g in winners.run(draws)["groups"]}
    draws[-1]["shares"][5] = int(draws[-1]["shares"][5] * 0.75)
    after = {g["group"]: g for g in winners.run(draws)["groups"]}
    assert before[5] and not after[5]["ok"] and after[5]["gap"] < -0.15


def test_too_few_draws_gives_nothing():
    assert winners.run(fake_draws(50)) is None
