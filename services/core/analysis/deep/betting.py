"""Testing by betting: online-learning agents wager on every draw at fair odds.

This is the reinforcement-learning idea turned into a rigorous test. Each agent starts with $1 and,
before every draw, spreads its money over the outcomes using only earlier draws. Bets are paid at
*fair* odds (no house cut), so if the draws are fair no strategy can grow its money on average:
its wealth is a martingale, and the chance it ever reaches $20 is at most 1 in 20 (Ville's
inequality). Reaching $20 is therefore evidence, at the 5% level, that the draws are predictable -
and unlike a p-value this stays valid however long you keep watching.

  TOTO  the agent puts weight w_i on each of the 49 numbers. A number is drawn with probability
        6/49, so a hit pays 49/6. Wealth is multiplied by sum_i w_i * [i drawn] * 49/6.
  4D    for every winning number and digit position the agent puts weight on the 10 digits; a hit
        pays 10. Wealth is multiplied by the average payoff over the draw's 23 numbers x 4 positions.

Half of every stake is always spread evenly (which returns exactly that half), so an agent can never
go broke on one bad draw. Agents: follow the hot numbers, follow the cold ("due") numbers, follow
recent draws, repeat the last draw, avoid the last draw, and a policy-gradient learner that adjusts
its own weights after each draw to maximise log-wealth. The average of all agents' wealth is itself a
valid test, so there is no need to pick the winner afterwards.
"""
from __future__ import annotations

import numpy as np

from .common import SEED, TOTO_K, TOTO_N, digits_of, fourd_all, thin, toto_indicator, toto_main
from .distinguisher import flawed_toto

MIX = 0.5            # share of each stake spread evenly
THRESHOLD = 20.0     # wealth that rejects fairness at the 5% level


def _softmax(z):
    z = z - z.max(-1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(-1, keepdims=True)


class Agent:
    name = ""
    about = ""

    def weights(self):               # distribution over outcomes, from the past only
        raise NotImplementedError

    def update(self, hit):           # hit: outcome frequencies of the draw just seen (sums to 1)
        raise NotImplementedError


class Hot(Agent):
    name, about = "Hot numbers", "more weight on what has come up most so far"
    sign = 1.0

    def __init__(self, shape):
        self.c = np.zeros(shape)
        self.n = 0

    def weights(self):
        if self.n < 20:
            return np.full_like(self.c, 1 / self.c.shape[-1])
        z = (self.c - self.c.mean(-1, keepdims=True)) / (self.c.std(-1, keepdims=True) + 1e-9)
        return _softmax(self.sign * 0.5 * z)

    def update(self, hit):
        self.c += hit
        self.n += 1


class Cold(Hot):
    name, about = "Cold (due) numbers", "more weight on what has come up least so far"
    sign = -1.0


class Recent(Agent):
    name, about = "Recent form", "more weight on what came up in the last 10 or so draws"

    def __init__(self, shape):
        self.e = np.full(shape, 1 / shape[-1])

    def weights(self):
        return self.e / self.e.sum(-1, keepdims=True)

    def update(self, hit):
        self.e = 0.9 * self.e + 0.1 * hit


class RepeatLast(Agent):
    name, about = "Repeat last draw", "all weight on what came up in the previous draw"
    invert = False

    def __init__(self, shape):
        self.last = np.full(shape, 1 / shape[-1])

    def weights(self):
        if not self.invert:
            return self.last
        w = (self.last == 0).astype(float) + 1e-12
        return w / w.sum(-1, keepdims=True)

    def update(self, hit):
        self.last = hit


class AvoidLast(RepeatLast):
    name, about = "Avoid last draw", "all weight on what did not come up in the previous draw"
    invert = True


class Learner(Agent):
    name, about = "Policy-gradient learner", "a softmax policy that nudges its own weights after every draw to grow log-wealth"

    def __init__(self, shape, odds, lr=0.05):
        self.theta = np.zeros(shape)
        self.odds, self.lr = odds, lr

    def weights(self):
        return _softmax(self.theta)

    def update(self, hit):
        w = _softmax(self.theta)
        mixed = MIX / w.shape[-1] + (1 - MIX) * w
        # gradient of log(payoff) for a softmax policy; hit already carries the draw's outcome frequencies
        pay = (mixed * hit).sum(-1, keepdims=True) * self.odds
        g = (1 - MIX) * self.odds * w * (hit - (w * hit).sum(-1, keepdims=True)) / np.maximum(pay, 1e-12)
        self.theta += self.lr * g


def _play(hits: np.ndarray, odds: float) -> dict:
    """hits: (T, ..., K) outcome frequencies per draw (each [..., K] slice sums to 1 after scaling by odds).
    Returns each agent's wealth path."""
    shape = hits.shape[1:]
    k = shape[-1]
    agents = [Hot(shape), Cold(shape), Recent(shape), RepeatLast(shape), AvoidLast(shape), Learner(shape, odds)]
    logw = np.zeros((len(agents), len(hits) + 1))
    for t, hit in enumerate(hits):
        for a, ag in enumerate(agents):
            w = MIX / k + (1 - MIX) * ag.weights()
            factor = ((w * hit).sum(-1) * odds).mean()        # average over positions (4D); a single value for TOTO
            logw[a, t + 1] = logw[a, t] + np.log(max(factor, 1e-300))
            ag.update(hit)
    wealth = np.exp(logw)
    combined = wealth.mean(0)
    return {"agents": agents, "wealth": wealth, "combined": combined}


def _summ(res: dict, dates: list[str] | None = None) -> dict:
    T = res["wealth"].shape[1]
    idx = thin(T, 300)
    rows = []
    for ag, w in zip(res["agents"], res["wealth"]):
        rows.append({"name": ag.name, "about": ag.about, "final": float(w[-1]), "max": float(w.max()),
                     "path": np.round(np.log10(w[idx]), 4).tolist()})
    c = res["combined"]
    crossed = int(np.argmax(c >= THRESHOLD)) if (c >= THRESHOLD).any() else None
    return {
        "agents": rows, "x": idx.tolist(), "draws": T - 1,
        "combined": {"final": float(c[-1]), "max": float(c.max()), "path": np.round(np.log10(c[idx]), 4).tolist(),
                     "crossed_at": crossed},
        # anytime-valid p-value: 1 / (largest wealth seen so far), capped at 1
        "p": float(min(1.0, 1 / c.max())), "threshold": THRESHOLD,
    }


def _toto_hits(main: np.ndarray) -> np.ndarray:
    return toto_indicator(main).astype(float) / TOTO_K      # frequencies; payoff = sum(w * hit) * 49


def _fourd_hits(nums: np.ndarray) -> np.ndarray:
    dig = digits_of(nums)                                    # (T,23,4)
    return np.eye(10)[dig].mean(1)                           # (T,4,10) digit frequencies per position


def analyse_toto(draws: list[dict]) -> dict:
    rng = np.random.default_rng(SEED + 5)
    main = toto_main(draws)
    out = _summ(_play(_toto_hits(main), TOTO_N))
    ctl = _summ(_play(_toto_hits(flawed_toto(len(main), rng)), TOTO_N))
    out["control"] = {"what": "half of the draws carry over one extra number from the draw before",
                      "final": ctl["combined"]["final"], "max": ctl["combined"]["max"],
                      "crossed_at": ctl["combined"]["crossed_at"], "path": ctl["combined"]["path"],
                      "best_agent": max(ctl["agents"], key=lambda a: a["final"])["name"]}
    out["odds"] = "a number that is drawn pays 49/6 (about 8.17 to 1)"
    return out


def analyse_fourd(draws: list[dict]) -> dict:
    rng = np.random.default_rng(SEED + 6)
    nums = fourd_all(draws)
    out = _summ(_play(_fourd_hits(nums), 10))
    flawed = rng.integers(0, 10000, nums.shape)
    lucky = rng.random(nums.shape) < 0.04                    # 4% of winning numbers get a forced last digit of 8
    flawed = np.where(lucky, flawed // 10 * 10 + 8, flawed)
    ctl = _summ(_play(_fourd_hits(flawed), 10))
    out["control"] = {"what": "the last digit is 8 about 13.6% of the time instead of 10%",
                      "final": ctl["combined"]["final"], "max": ctl["combined"]["max"],
                      "crossed_at": ctl["combined"]["crossed_at"], "path": ctl["combined"]["path"],
                      "best_agent": max(ctl["agents"], key=lambda a: a["final"])["name"]}
    out["odds"] = "a correct digit pays 10 to 1"
    return out
