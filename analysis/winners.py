"""Winner counts against expected: did each TOTO prize group have a plausible number of winners?

This looks at the tickets, not the draw, so it never touches the fairness verdict.

Tickets sold. Groups 3 and 4 share a fixed 5.5% and 3% of the prize pool, so winners x share amount gives the pool, and
the pool is 54% of the stakes after GST (TOTO Game Rules, 2 Mar 2026, clauses 5.4 and 5.5). Each $1 buys one set of six
numbers, and every set counts on its own, also inside a System entry (clause 5.8). The GST part is not known per draw,
so the overall level is fitted from the winner counts.

Popular numbers. When the numbers drawn are ones people like, every group has more winners. Each number gets a weight:
a share of the sets is random, the rest picks six numbers in proportion to their weights, and the expected winners of
every group follow exactly. The fit starts from picks.popularity_model(), which ranks numbers but pools Groups 5 and 7
and cannot give an expected count per group.

Normal spread. Players also like some combinations, so counts still vary more than chance alone. The normal range is
the middle 99% of past draws, each predicted by a model that never saw it. A group is compared with the other groups of
the same draw (the ratios), which removes what they share; "all groups" compares the draw with its sales.

    python -m analysis.winners        # each group's range, the latest draw and the most unusual draws
"""
from __future__ import annotations

from math import comb

import numpy as np
from scipy.optimize import least_squares

GROUPS = (3, 4, 5, 6, 7)            # Groups 1 and 2 have too few winners per draw to check
COMBOS = {1: 1, 2: 6, 3: 6 * 42, 4: 15 * 42, 5: 15 * comb(42, 2), 6: 20 * comb(42, 2), 7: 20 * comb(42, 3)}
SETS = comb(49, 6)
POOL_SHARE = {3: 0.055, 4: 0.03}    # share of the prize pool
POOL_OF_SALES = 0.54
MIDDLE = 0.99                       # the normal range holds this share of past draws
FOLDS = 10
RECENT = 26                         # about three months: the window for a lasting fault
MIN_DRAWS = 200
SPREAD = np.array([0.20, 0.16, 0.09, 0.085, 0.05])   # rough spread per group, only used to weigh the fit
ALL = "all"


# ---------------------------------------------------------------- data
def load(conn) -> list[dict]:
    """Every 6/49 draw with all seven groups on record. A group with no share amount had no winner."""
    from analysis import stats
    prizes: dict[int, dict[int, tuple]] = {}
    for r in conn.execute("SELECT draw_no, prize_group, share_amount, winning_shares FROM toto_prizes"):
        prizes.setdefault(r[0], {})[r[1]] = (r[2] or 0, r[3] or 0)
    out = []
    for r in conn.execute("SELECT draw_no, draw_date, n1, n2, n3, n4, n5, n6, additional FROM toto_draws "
                          "WHERE draw_no >= ? ORDER BY draw_no", (stats.TOTO_49_FIRST_DRAW,)):
        p = prizes.get(r[0], {})
        if all(g in p for g in COMBOS) and all(p[g][1] for g in GROUPS):
            out.append({"no": r[0], "date": r[1], "nums": list(r[2:8]), "add": r[8],
                        "shares": {g: p[g][1] for g in COMBOS}, "amounts": {g: p[g][0] for g in COMBOS}})
    return out


def sets_sold(draw: dict) -> float:
    """Sets of six numbers sold at $1 each, before the GST level is fitted."""
    pool = sum(draw["shares"][g] * draw["amounts"][g] for g in POOL_SHARE) / sum(POOL_SHARE.values())
    return pool / POOL_OF_SALES


# ---------------------------------------------------------------- popularity model
def _symmetric(power_sums: np.ndarray) -> list[np.ndarray]:
    """Elementary symmetric sums e0..e6 from power sums p1..p6 (Newton): the total weight of all k-number sets."""
    e = [np.ones(len(power_sums))]
    for k in range(1, 7):
        e.append(sum((-1) ** (i - 1) * e[k - i] * power_sums[:, i - 1] for i in range(1, k + 1)) / k)
    return e


def win_ratio(weights: np.ndarray, nums: np.ndarray, add: np.ndarray) -> np.ndarray:
    """Winners per group for sets chosen in proportion to the weights, relative to sets chosen at random."""
    powers = np.stack([weights ** k for k in range(1, 7)], 1)
    total, main, extra = powers.sum(0), powers[nums].sum(1), powers[add]
    em, er = _symmetric(main), _symmetric(total - main - extra)
    every, wa = _symmetric(total[None])[6][0], weights[add]
    won = {3: em[5] * er[1], 4: em[4] * wa * er[1], 5: em[4] * er[2], 6: em[3] * wa * er[2], 7: em[3] * er[3]}
    return np.stack([won[g] / every * SETS / COMBOS[g] for g in GROUPS], 1)


def _predict(p: np.ndarray, nums: np.ndarray, add: np.ndarray) -> np.ndarray:
    random_share = 1 / (1 + np.exp(-p[1]))
    return np.exp(p[0]) * (random_share + (1 - random_share) * win_ratio(np.exp(p[2:]), nums, add))


def _fit(log_ratio: np.ndarray, nums: np.ndarray, add: np.ndarray, start: np.ndarray) -> np.ndarray:
    def loss(p):
        return np.r_[((log_ratio - np.log(_predict(p, nums, add))) / SPREAD).ravel(), p[2:]]   # weights shrink to equal
    return least_squares(loss, np.r_[0.03, 0.5, start], loss="soft_l1", max_nfev=40).x


# ---------------------------------------------------------------- the check
class Check:
    """Residuals of every draw (log of actual / expected) and the normal range of each group."""

    def __init__(self, draws: list[dict], start=None):
        self.draws, n = draws, len(draws)
        self.nums = np.array([d["nums"] for d in draws]) - 1
        self.add = np.array([d["add"] for d in draws]) - 1
        self.sold = np.array([sets_sold(d) for d in draws])
        self.actual = np.array([[d["shares"][g] for g in GROUPS] for d in draws], float)
        self.even = self.sold[:, None] * np.array([COMBOS[g] for g in GROUPS]) / SETS
        y = np.log(self.actual / self.even)
        start = np.zeros(49) if start is None else np.asarray(start, float)
        self.fitted = np.zeros_like(y)            # each draw predicted by a fit without it
        levels = []
        for fold in np.array_split(np.random.default_rng(0).permutation(n), FOLDS):
            rest = np.setdiff1d(np.arange(n), fold)
            p = _fit(y[rest], self.nums[rest], self.add[rest], start)
            self.fitted[fold] = np.log(_predict(p, self.nums[fold], self.add[fold]))
            levels.append(np.exp(p[0]))
        self.level = float(np.mean(levels))
        self.resid = y - self.fitted
        self.links = self._links(self.resid)
        self.gap = self.against_others(self.resid)
        self.low, self.high = self._range(self.gap)

    @staticmethod
    def _links(resid):
        """How each group moves with the other four in the same draw."""
        out = []
        for j in range(len(GROUPS)):
            others = np.delete(resid, j, 1)
            out.append(np.linalg.lstsq(np.c_[np.ones(len(resid)), others], resid[:, j], rcond=None)[0])
        return out

    def against_others(self, resid, links=None):
        """One column per group (the part the other groups do not explain), then all groups against sales."""
        links = links or self.links
        cols = [resid[:, j] - np.c_[np.ones(len(resid)), np.delete(resid, j, 1)] @ links[j] for j in range(len(GROUPS))]
        return np.c_[np.array(cols).T, resid[:, 2:].mean(1)]     # Groups 5-7 have thousands of winners each

    @staticmethod
    def _range(gap):
        tail = (1 - MIDDLE) / 2
        return np.quantile(gap, tail, 0), np.quantile(gap, 1 - tail, 0)

    def held_out(self) -> np.ndarray:
        """Set the range on the first half of the draws; the share of the second half inside it."""
        h = len(self.gap) // 2
        links = self._links(self.resid[:h])
        lo, hi = self._range(self.against_others(self.resid[:h], links))
        later = self.against_others(self.resid[h:], links)
        return ((later >= lo) & (later <= hi)).mean(0)

    def flagged_with(self, column: int, missing: float) -> float:
        """Plant a fault: drop this share of one group's winners in every draw (or of all groups for the last
        column). Returns the share of draws in which the check falls below its range."""
        resid = self.resid.copy()
        js = range(len(GROUPS)) if column == len(GROUPS) else (column,)
        rng = np.random.default_rng([column, int(missing * 1000)])
        for j in js:
            left = rng.binomial(self.actual[:, j].astype(int), 1 - missing)
            resid[:, j] += np.log(np.maximum(left, 0.5) / self.actual[:, j])
        return float((self.against_others(resid)[:, column] < self.low[column]).mean())

    def caught(self, column: int, power: float = 0.9) -> float | None:
        """The smallest one-draw shortfall (in steps of 1%) caught in at least `power` of draws."""
        lo, hi = 1, 99
        if self.flagged_with(column, hi / 100) < power:
            return None
        while lo < hi:
            mid = (lo + hi) // 2
            lo, hi = (lo, mid) if self.flagged_with(column, mid / 100) >= power else (mid + 1, hi)
        return lo / 100

    def recent(self) -> dict:
        """The average of the last RECENT draws against every run of that many draws, for a small lasting fault."""
        kernel = np.ones(RECENT) / RECENT
        runs = np.stack([np.convolve(self.gap[:, j], kernel, "valid") for j in range(self.gap.shape[1])], 1)
        lo, hi = self._range(runs)
        caught = 1 - np.exp(lo - np.quantile(runs, 0.9, 0))      # shifts 90% of the runs below the range
        return {"now": runs[-1], "low": lo, "high": hi, "caught": caught}


def run(draws: list[dict], start=None) -> dict | None:
    """Everything the page shows, or None when there are too few draws."""
    if len(draws) < MIN_DRAWS:
        return None
    c = Check(draws, start)
    held, recent = c.held_out(), c.recent()
    inside = (c.gap >= c.low) & (c.gap <= c.high)
    last, i = draws[-1], len(draws) - 1
    names = [*GROUPS, ALL]
    # What this draw's count would be if the group sat exactly where the other groups say
    centre = np.r_[np.log(c.actual[i]), np.log(c.actual[i, 2:].sum())] - c.gap[i]
    actual = np.r_[c.actual[i], c.actual[i, 2:].sum()]
    rows = []
    for j, g in enumerate(names):
        near = np.abs(c.gap[:, j])
        rows.append({
            "group": g, "low": float(np.expm1(c.low[j])), "high": float(np.expm1(c.high[j])),
            "held_out": float(held[j]), "caught": c.caught(j),
            "recent": float(np.expm1(recent["now"][j])), "recent_low": float(np.expm1(recent["low"][j])),
            "recent_high": float(np.expm1(recent["high"][j])), "recent_caught": float(recent["caught"][j]),
            "recent_ok": bool(recent["low"][j] <= recent["now"][j] <= recent["high"][j]),
            "actual": int(actual[j]), "expected": float(np.exp(centre[j])),
            "from": float(np.exp(centre[j] + c.low[j])), "to": float(np.exp(centre[j] + c.high[j])),
            "gap": float(np.expm1(c.gap[i, j])), "ok": bool(inside[i, j]),
            "as_far": float((near >= near[i]).mean()),            # share of all draws at least this far out
        })
    scale = np.maximum(np.abs(c.low), np.abs(c.high))
    far = np.abs(c.gap) / scale
    odd = []
    for k in np.argsort(-far.max(1))[:5]:
        j = int(far[k].argmax())
        odd.append({"no": draws[k]["no"], "date": draws[k]["date"], "nums": draws[k]["nums"], "add": draws[k]["add"],
                    "group": names[j], "gap": float(np.expm1(c.gap[k, j])),
                    "actual": int(np.r_[c.actual[k], c.actual[k, 2:].sum()][j])})
    totals = [{"group": g, "actual": int(sum(d["shares"][g] for d in draws)),
               "expected": float((c.sold * c.level).sum() * COMBOS[g] / SETS)} for g in COMBOS]
    return {
        "n": len(draws), "first": draws[0]["date"], "last": {"no": last["no"], "date": last["date"]},
        "sold": float(c.sold[i] * c.level), "level": c.level, "middle": MIDDLE, "recent_n": RECENT,
        "groups": rows, "totals": totals, "odd": odd,
        "any_outside": float((~inside).any(1).mean()),           # draws with at least one of the six checks outside
        "series": {"no": [d["no"] for d in draws], "date": [d["date"] for d in draws],
                   "gap": {str(g): [round(float(v), 4) for v in np.expm1(c.gap[:, j])] for j, g in enumerate(names)}},
    }


def from_db(conn) -> dict | None:
    from analysis import picks
    return run(load(conn), picks.popularity_model(conn)["coef"])


def main() -> None:
    from sgpools import db
    conn = db.connect()
    try:
        r = from_db(conn)
    finally:
        conn.close()
    if r is None:
        raise SystemExit(f"Needs at least {MIN_DRAWS} draws with prize data.")
    print(f"{r['n']} draws from {r['first']} to {r['last']['date']}; about {r['sold']:,.0f} sets sold in draw {r['last']['no']}")
    print(f"{'':7}{'actual':>10}{'expected':>10}{'normal range':>20}{'  ok':>5}{'held out':>10}{'caught':>8}{'last ' + str(RECENT):>9}{'caught':>8}")
    for g in r["groups"]:
        print(f"{str(g['group']):7}{g['actual']:>10,}{g['expected']:>10,.0f}{g['from']:>11,.0f}-{g['to']:<8,.0f}"
              f"{'yes' if g['ok'] else 'NO':>5}{g['held_out']:>10.1%}{g['caught'] or float('nan'):>8.0%}{g['recent']:>+9.1%}{g['recent_caught']:>8.1%}")
    print("Most unusual draws:")
    for o in r["odd"]:
        print(f"  {o['no']} ({o['date']}) {o['nums']} + {o['add']}: Group {o['group']} {o['gap']:+.0%} ({o['actual']:,} winners)")
    print(f"{r['any_outside']:.1%} of draws have at least one check outside its range.")


if __name__ == "__main__":
    main()
