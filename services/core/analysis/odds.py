"""Odds by prize group and the average return of a $1 bet, for both games."""
from __future__ import annotations

from math import comb
from statistics import median

from analysis import picks, stats

TOTO_NEED = {1: "6 numbers", 2: "5 numbers + additional", 3: "5 numbers", 4: "4 numbers + additional",
             5: "4 numbers", 6: "3 numbers + additional", 7: "3 numbers"}
# 4D prize per $1 bet (Singapore Pools fixed prizes). Small bets pay on the top 3 prizes only.
FOURD_SMALL = {"first": 3000, "second": 2000, "third": 800}
FOURD_NUMS = {"first": 1, "second": 1, "third": 1, "starter": 10, "consolation": 10}


def toto_group_combos() -> dict[int, int]:
    """Winning combinations of 6 from 49 for each prize group (the additional number is one of the other 43)."""
    out = {}
    for (m, add), g in picks.TOTO_GROUPS.items():
        if g == 1:
            out[1] = 1
            continue
        # m main numbers matched; of the 6-m others, `add` of them is the additional number
        out[g] = comb(6, m) * (comb(1, 1) * comb(42, 6 - m - 1) if add else comb(42, 6 - m))
    return out


def odds_data(conn) -> dict:
    """TOTO odds per group and the average return of a $1 set. Groups 1 and 2 have no prize amount when
    nobody wins them: for Group 1 the whole prize (the draw's Group 1 amount) is what a sole winner would
    have got, so that is used; for Group 2 the median paid share stands in."""
    combos = toto_group_combos()
    shares: dict[int, list[int]] = {g: [] for g in combos}
    per_draw: dict[int, dict[int, int | None]] = {}
    for r in conn.execute("SELECT draw_no, prize_group, share_amount FROM toto_prizes WHERE draw_no >= ?",
                          (stats.TOTO_49_FIRST_DRAW,)):
        per_draw.setdefault(r["draw_no"], {})[r["prize_group"]] = r["share_amount"]
        if r["share_amount"] is not None:
            shares[r["prize_group"]].append(r["share_amount"])
    pool = {r["draw_no"]: r["group1_prize"] for r in conn.execute(
        "SELECT draw_no, group1_prize FROM toto_draws WHERE draw_no >= ?", (stats.TOTO_49_FIRST_DRAW,))}
    g2_typical = median(shares[2]) if shares[2] else 0
    amounts: dict[int, list[float]] = {g: [] for g in combos}
    returns = []
    for d, p in per_draw.items():
        if len(p) != len(combos):
            continue
        amt = dict(p)
        if amt[1] is None:
            amt[1] = pool.get(d)
        if amt[2] is None:
            amt[2] = g2_typical
        if any(v is None for v in amt.values()):
            continue
        for g, v in amt.items():
            amounts[g].append(v)
        returns.append(sum(combos[g] / picks.TOTO_ODDS * v for g, v in amt.items()))
    returns.sort()
    full = returns
    groups = [{"group": g, "need": TOTO_NEED[g], "combos": combos[g], "odds": picks.TOTO_ODDS / combos[g],
               "median": median(shares[g]) if shares[g] else None,
               "mean": sum(amounts[g]) / len(amounts[g]) if amounts[g] else None,
               "fixed": len(set(shares[g])) == 1} for g in sorted(combos)]
    for gr in groups:
        gr["return"] = (gr["mean"] or 0) * gr["combos"] / picks.TOTO_ODDS
    fourd = []
    for cat, k in FOURD_NUMS.items():
        fourd.append({"cat": cat, "numbers": k, "odds": 10000 / k, "big": picks.FOURD_BIG[cat],
                      "small": FOURD_SMALL.get(cat, 0)})
    return {
        "groups": groups, "toto_any": sum(combos.values()), "draws": len(full),
        "toto_return": sum(returns) / len(returns) if returns else None,
        "toto_return_median": median(returns) if returns else None,
        "toto_return_range": [returns[0], returns[-1]] if returns else None,
        "toto_above_1": sum(r > 1 for r in returns),
        "fourd": fourd,
        "big_return": sum(r["big"] * r["numbers"] for r in fourd) / 10000,
        "small_return": sum(r["small"] * r["numbers"] for r in fourd) / 10000,
    }
