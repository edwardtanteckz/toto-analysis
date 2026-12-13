"""Policy network + PPO update.

The network scores every item (a TOTO number, or a 4D position/digit cell) with the same small MLP,
applied to that item's history features plus a learned embedding of the item's identity. Sharing one
scorer across items keeps the network small and lets it learn "items that look like X score higher";
the identity embedding lets it learn a fixed preference for particular numbers if the data supported one.
A value head on the mean-pooled hidden state gives the baseline for the advantage.

TOTO tickets are sampled as 6 numbers without replacement (Gumbel top-k), which is a Plackett-Luce
sample; its log-probability is the sum of the 6 successive softmax choices. 4D tickets are 4 independent
digits, one softmax per position.
"""
from __future__ import annotations

import math

import torch
import torch.nn as nn
import torch.nn.functional as F

TOTO_K = 6
MAX_ENTROPY = {"toto": math.log(49), "fourd": 4 * math.log(10)}  # uniform policy


class Policy(nn.Module):
    def __init__(self, n_items: int, n_feat: int, hidden: int, layers: int, emb: int = 8):
        super().__init__()
        self.n_items = n_items
        self.emb = nn.Embedding(n_items, emb)
        blocks, d = [], n_feat + emb
        for _ in range(layers):
            blocks += [nn.Linear(d, hidden), nn.LayerNorm(hidden), nn.GELU()]
            d = hidden
        self.body = nn.Sequential(*blocks)
        self.logit = nn.Linear(hidden, 1)
        self.value = nn.Sequential(nn.Linear(hidden, hidden), nn.GELU(), nn.Linear(hidden, 1))
        nn.init.zeros_(self.logit.weight)   # start from the uniform (random-ticket) policy
        nn.init.zeros_(self.logit.bias)

    def forward(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        """x (B, n_items, n_feat) -> logits (B, n_items), value (B,)."""
        ids = torch.arange(self.n_items, device=x.device).expand(x.shape[0], -1)
        h = self.body(torch.cat([x, self.emb(ids)], -1))
        return self.logit(h).squeeze(-1), self.value(h.mean(1)).squeeze(-1)


# ---------------------------------------------------------------- action distributions
def toto_sample(logits: torch.Tensor, m: int) -> torch.Tensor:
    """m tickets per state: (B, m, 6) item indices in sampled order (Gumbel top-k = Plackett-Luce)."""
    g = -torch.log(-torch.log(torch.rand(logits.shape[0], m, logits.shape[1], device=logits.device).clamp_min(1e-12)))
    return (logits.unsqueeze(1) + g).topk(TOTO_K, dim=-1).indices


def toto_logprob(logits: torch.Tensor, acts: torch.Tensor) -> torch.Tensor:
    """Plackett-Luce log-probability of ordered tickets. logits (B, 49), acts (B, m, 6) -> (B, m)."""
    L = logits.unsqueeze(1).expand(-1, acts.shape[1], -1)
    taken = torch.zeros_like(L, dtype=torch.bool)
    lp = torch.zeros(acts.shape[:2], device=logits.device)
    for j in range(TOTO_K):
        masked = L.masked_fill(taken, float("-inf"))
        lp = lp + masked.gather(-1, acts[..., j:j + 1]).squeeze(-1) - torch.logsumexp(masked, -1)
        taken = taken.scatter(-1, acts[..., j:j + 1], True)
    return lp


def toto_entropy(logits: torch.Tensor) -> torch.Tensor:
    """Entropy of the first pick (a cheap, monotone proxy for how spread out the policy is); max ln 49."""
    p = logits.softmax(-1)
    return -(p * logits.log_softmax(-1)).sum(-1)


_LAG_S, _LAG_W = None, None


def toto_set_prob(logits: torch.Tensor, sets: torch.Tensor) -> torch.Tensor:
    """Exact probability that a Gumbel top-6 (Plackett-Luce) ticket equals each given set, in any order.

    With weights w = exp(logits) and r_i = w_i / (sum of weights outside the set), the set comes out first
    exactly when its 6 items all "arrive" before every other item in an exponential race, which gives
    P(S) = integral_0^inf prod_i (1 - exp(-r_i s)) e^-s ds, evaluated with 40-point Gauss-Laguerre quadrature
    (exact to ~1e-13 vs summing all 720 orderings). logits (B, 49), sets (B, n, 6) -> (B, n).
    """
    global _LAG_S, _LAG_W
    if _LAG_S is None:
        import numpy as np
        s, w = np.polynomial.laguerre.laggauss(40)
        _LAG_S, _LAG_W = torch.tensor(s), torch.tensor(w)
    s, wq = _LAG_S.to(logits.device), _LAG_W.to(logits.device)
    w = (logits.double() - logits.double().amax(-1, keepdim=True)).exp()            # (B, 49)
    ws = w.gather(-1, sets.flatten(1)).view(sets.shape)                              # (B, n, 6)
    r = ws / (w.sum(-1, keepdim=True).unsqueeze(-1) - ws.sum(-1, keepdim=True))      # (B, n, 6)
    f = (1 - torch.exp(-r.unsqueeze(-1) * s)).prod(-2)                               # (B, n, 40)
    return (f * wq).sum(-1)


def fourd_sample(logits: torch.Tensor, m: int) -> torch.Tensor:
    """(B, 40) -> (B, m, 4) digits."""
    probs = logits.view(-1, 4, 10).softmax(-1)
    d = torch.multinomial(probs.reshape(-1, 10), m, replacement=True)       # (B*4, m)
    return d.view(-1, 4, m).transpose(1, 2)


def fourd_logprob(logits: torch.Tensor, acts: torch.Tensor) -> torch.Tensor:
    lp = logits.view(-1, 1, 4, 10).log_softmax(-1).expand(-1, acts.shape[1], -1, -1)
    return lp.gather(-1, acts.unsqueeze(-1)).squeeze(-1).sum(-1)


def fourd_entropy(logits: torch.Tensor) -> torch.Tensor:
    lp = logits.view(-1, 4, 10).log_softmax(-1)
    return -(lp.exp() * lp).sum((-1, -2))   # max 4 ln 10


# ---------------------------------------------------------------- payouts (torch, batched)
def toto_payout(acts: torch.Tensor, win: torch.Tensor, add: torch.Tensor, shares: torch.Tensor):
    """acts (B, m, 6); win (B, 49) bool; add (B,); shares (B, 8) -> payout (B, m), matched (B, m)."""
    k = win.unsqueeze(1).expand(-1, acts.shape[1], -1).gather(-1, acts).sum(-1)
    a = (acts == add.view(-1, 1, 1)).any(-1)
    g = torch.zeros_like(k)
    g = torch.where(k == 6, 1, g)
    g = torch.where((k == 5) & a, 2, torch.where((k == 5) & ~a, 3, g))
    g = torch.where((k == 4) & a, 4, torch.where((k == 4) & ~a, 5, g))
    g = torch.where((k == 3) & a, 6, torch.where((k == 3) & ~a, 7, g))
    return shares.gather(-1, g), k


def fourd_payout(acts: torch.Tensor, winners: torch.Tensor, prizes: torch.Tensor):
    """acts (B, m, 4) digits; winners (B, 23) ints; prizes (B, 23) -> payout (B, m), best digits in place (B, m)."""
    num = (acts * torch.tensor([1000, 100, 10, 1], device=acts.device)).sum(-1)               # (B, m)
    pay = ((num.unsqueeze(-1) == winners.unsqueeze(1)) * prizes.unsqueeze(1)).sum(-1)
    wd = torch.stack([(winners // 10 ** (3 - p)) % 10 for p in range(4)], -1)              # (B, 23, 4)
    best = (acts.unsqueeze(2) == wd.unsqueeze(1)).sum(-1).amax(-1)
    return pay, best


def fourd_expected_payout(logits: torch.Tensor, winners: torch.Tensor, prizes: torch.Tensor) -> torch.Tensor:
    """Exact expected payout of the factorised 4D policy: sum over winning slots of prize * P(ticket = winner)."""
    lp = logits.view(-1, 4, 10).log_softmax(-1)                                            # (B, 4, 10)
    wd = torch.stack([(winners.clamp_min(0) // 10 ** (3 - p)) % 10 for p in range(4)], -1)  # (B, 23, 4)
    lpw = lp.unsqueeze(1).expand(-1, winners.shape[1], -1, -1).gather(-1, wd.unsqueeze(-1)).squeeze(-1).sum(-1)
    return (lpw.exp() * prizes * (winners >= 0)).sum(-1)


# ---------------------------------------------------------------- PPO
def ppo_update(net: Policy, opt: torch.optim.Optimizer, game: str, x: torch.Tensor, acts: torch.Tensor,
               ret: torch.Tensor, old_lp: torch.Tensor, hp: dict) -> dict:
    """One PPO update on a batch of states x, sampled tickets acts, and (clipped) returns ret (B, m)."""
    logprob = toto_logprob if game == "toto" else fourd_logprob
    entropy = toto_entropy if game == "toto" else fourd_entropy
    with torch.no_grad():
        _, v = net(x)
        adv = ret - v.unsqueeze(1)
        adv = (adv - adv.mean()) / (adv.std() + 1e-8)
    stats = {}
    for _ in range(int(hp["ppo_epochs"])):
        logits, v = net(x)
        lp = logprob(logits, acts)
        ratio = (lp - old_lp).exp()
        pg = -torch.min(ratio * adv, ratio.clamp(1 - hp["clip_eps"], 1 + hp["clip_eps"]) * adv).mean()
        vl = F.mse_loss(v.unsqueeze(1).expand_as(ret), ret)
        ent_s = entropy(logits)
        ent = ent_s.mean()
        # entropy floor: a steep penalty for every state whose policy is more concentrated than the floor, so an
        # agent cannot collapse onto a few tickets that happened to win big on the draws it has seen
        floor = hp["entropy_floor"] * MAX_ENTROPY[game]
        floor_pen = F.relu(floor - ent_s).mean()
        loss = pg + hp["value_coef"] * vl - hp["entropy_coef"] * ent + hp["entropy_floor_coef"] * floor_pen
        opt.zero_grad(set_to_none=True)
        loss.backward()
        gn = nn.utils.clip_grad_norm_(net.parameters(), hp["max_grad_norm"])
        opt.step()
        stats = {"policy_loss": pg.item(), "value_loss": vl.item(), "entropy": ent.item(), "floor_penalty": floor_pen.item(), "grad_norm": float(gn),
                 "approx_kl": (old_lp - lp).mean().item(), "clip_frac": ((ratio - 1).abs() > hp["clip_eps"]).float().mean().item()}
    return stats
