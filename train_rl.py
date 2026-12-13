#!/usr/bin/env python3
"""Train the deep RL agent (PPO) with Population Based Training (PBT) for a fixed wall-clock budget.

A population of agents trains in parallel. Every round, each agent runs PPO updates on the training draws,
then all are scored on the validation draws (2023-2024). The worst quarter copies the weights, optimiser
state and hyperparameters of a random agent from the best quarter, then perturbs those hyperparameters
(x0.8 or x1.25, or a fresh draw for discrete ones). That is the fine-tuning during training: hyperparameters
follow the agents that do well, instead of being fixed up front.

When the budget runs out, the agent with the best validation score is evaluated once on the held-out test
draws (2025 onwards) against a uniformly random ticket.

    python train_rl.py --game toto --hours 6
    python train_rl.py --game fourd --hours 6
    python train_rl.py --game toto --rounds 3        # quick smoke test
    python train_rl.py --game toto --finalize        # test the saved best checkpoint of an interrupted run

Writes data/rl/<game>.json after every round (the report reads it, so it can show a run in progress)
and the best weights to models/rl_<game>_best.pt.
"""
from __future__ import annotations

import argparse
import copy
import json
import logging
import math
import os
import random
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import torch

from rl import agent as A
from rl import envs
from sgpools import db

ROOT = Path(__file__).resolve().parent
OUT_DIR = ROOT / "data" / "rl"
MODEL_DIR = ROOT / "models"
log = logging.getLogger("train_rl")

# ---------------------------------------------------------------- hyperparameters
# kind: log (log-uniform, perturbed multiplicatively), lin (uniform, perturbed), choice (resampled),
# arch (fixed for an agent's lifetime; inherited when an agent is copied, since the weights depend on it)
SPACE = {
    "learning_rate":    {"kind": "log", "lo": 1e-5, "hi": 3e-3, "desc": "Adam step size"},
    "entropy_coef":     {"kind": "log", "lo": 1e-4, "hi": 1e-1, "desc": "Bonus for keeping the policy spread out (exploration)"},
    "clip_eps":         {"kind": "lin", "lo": 0.05, "hi": 0.35, "desc": "PPO clip range: how far one update may move the policy"},
    "value_coef":       {"kind": "lin", "lo": 0.1, "hi": 1.0, "desc": "Weight of the value (baseline) loss"},
    "max_grad_norm":    {"kind": "lin", "lo": 0.2, "hi": 2.0, "desc": "Gradient-norm clipping"},
    "weight_decay":     {"kind": "log", "lo": 1e-6, "hi": 1e-2, "desc": "AdamW L2 regularisation"},
    "reward_clip":      {"kind": "log", "lo": 20.0, "hi": 5000.0, "desc": "Cap on the payout used for learning (stops one rare big win dominating a batch)"},
    "batch_draws":      {"kind": "choice", "values": [32, 64, 128, 256], "desc": "Training draws per PPO update"},
    "tickets_per_draw": {"kind": "choice", "values": [4, 8, 16, 32], "desc": "Tickets sampled per draw per update"},
    "ppo_epochs":       {"kind": "choice", "values": [1, 2, 4, 8], "desc": "Gradient steps per batch"},
    "hidden":           {"kind": "arch", "values": [32, 64, 128, 256], "desc": "Width of the per-item scorer"},
    "layers":           {"kind": "arch", "values": [1, 2, 3], "desc": "Depth of the per-item scorer"},
}
FIXED = {
    "entropy_floor": 0.9, "entropy_floor_coef": 10.0,
    "item_embedding_dim": 8, "adam_betas": [0.9, 0.999], "reward_scale": 0.1, "advantage_norm": "per batch",
    "discount_gamma": "n/a (one-step episodes: a ticket cannot change future draws)",
}
PBT = {"population": 8, "updates_per_round": 150, "truncation": 0.25, "perturb_factors": [0.8, 1.25],
       "resample_prob": 0.25, "eval_tickets_toto": 4096, "min_rounds_before_exploit": 3}


def sample_hp(rng: random.Random) -> dict:
    hp = {}
    for k, s in SPACE.items():
        if s["kind"] == "log":
            hp[k] = math.exp(rng.uniform(math.log(s["lo"]), math.log(s["hi"])))
        elif s["kind"] == "lin":
            hp[k] = rng.uniform(s["lo"], s["hi"])
        else:
            hp[k] = rng.choice(s["values"])
    return hp


def perturb(hp: dict, rng: random.Random) -> dict:
    hp = dict(hp)
    for k, s in SPACE.items():
        if s["kind"] in ("log", "lin"):
            hp[k] = min(max(hp[k] * rng.choice(PBT["perturb_factors"]), s["lo"]), s["hi"])
        elif s["kind"] == "choice" and rng.random() < PBT["resample_prob"]:
            hp[k] = rng.choice(s["values"])
    return hp


# ---------------------------------------------------------------- workers
class Worker:
    def __init__(self, wid: int, hp: dict, n_items: int, n_feat: int, device: str):
        self.id, self.hp = wid, hp
        self.net = A.Policy(n_items, n_feat, hp["hidden"], hp["layers"]).to(device)
        self.opt = torch.optim.AdamW(self.net.parameters(), lr=hp["learning_rate"],
                                     betas=tuple(FIXED["adam_betas"]), weight_decay=hp["weight_decay"])
        self.updates = 0
        self.lineage = [wid]

    def set_opt_hp(self):
        for g in self.opt.param_groups:
            g["lr"], g["weight_decay"] = self.hp["learning_rate"], self.hp["weight_decay"]

    def copy_from(self, other: "Worker", hp: dict, n_items: int, n_feat: int, device: str):
        self.hp = hp
        self.net = A.Policy(n_items, n_feat, hp["hidden"], hp["layers"]).to(device)
        self.net.load_state_dict(other.net.state_dict())
        self.opt = torch.optim.AdamW(self.net.parameters(), lr=hp["learning_rate"],
                                     betas=tuple(FIXED["adam_betas"]), weight_decay=hp["weight_decay"])
        self.opt.load_state_dict(other.opt.state_dict())
        self.set_opt_hp()
        self.lineage = other.lineage + [self.id]


class Trainer:
    def __init__(self, game: str, device: str, seed: int = 0):
        self.game, self.device = game, device
        conn = db.connect()
        try:
            self.D = envs.load(conn, game)
        finally:
            conn.close()
        D = self.D
        self.X = torch.tensor(D.feats, device=device)
        self.n_items, self.n_feat = D.n_items, D.feats.shape[-1]
        if game == "toto":
            self.win = torch.tensor(D.win, device=device)
            self.add = torch.tensor(D.add, device=device)
            self.shares = torch.tensor(D.shares, dtype=torch.float32, device=device)
        else:
            self.winners = torch.tensor(D.winners, device=device)
            self.prizes = torch.tensor(D.prizes, dtype=torch.float32, device=device)
        self.idx = {k: torch.tensor(v, device=device) for k, v in D.split.items()}
        if game == "toto":  # tickets reaching Groups 1-4 per val/test draw, for exact evaluation
            self.rare_sets = {}
            for k in ("val", "test"):
                sets, self.rare_groups = envs.toto_rare_sets(D, D.split[k])
                self.rare_sets[k] = torch.tensor(sets, device=device)
            self.rare_groups = torch.tensor(self.rare_groups, device=device)
        self.rng = random.Random(seed)
        torch.manual_seed(seed)

    # -- environment step for a batch of draws
    def payout(self, rows: torch.Tensor, acts: torch.Tensor):
        if self.game == "toto":
            return A.toto_payout(acts, self.win[rows], self.add[rows], self.shares[rows])
        return A.fourd_payout(acts, self.winners[rows], self.prizes[rows])

    def sample(self, logits: torch.Tensor, m: int) -> torch.Tensor:
        return A.toto_sample(logits, m) if self.game == "toto" else A.fourd_sample(logits, m)

    def logprob(self, logits, acts):
        return A.toto_logprob(logits, acts) if self.game == "toto" else A.fourd_logprob(logits, acts)

    def train_round(self, w: Worker) -> dict:
        hp, tr = w.hp, self.idx["train"]
        pays, matches, last = [], [], {}
        w.net.train()
        for _ in range(PBT["updates_per_round"]):
            rows = tr[torch.randint(len(tr), (int(hp["batch_draws"]),), device=self.device)]
            x = self.X[rows]
            with torch.no_grad():
                logits, _ = w.net(x)
                acts = self.sample(logits, int(hp["tickets_per_draw"]))
                old_lp = self.logprob(logits, acts)
                pay, k = self.payout(rows, acts)
            ret = (pay.clamp(max=hp["reward_clip"]) - 1.0) * FIXED["reward_scale"]
            last = A.ppo_update(w.net, w.opt, self.game, x, acts, ret, old_lp,
                                {**hp, "entropy_floor": FIXED["entropy_floor"], "entropy_floor_coef": FIXED["entropy_floor_coef"]})
            pays.append(pay.mean().item())
            matches.append(k.float().mean().item())
            w.updates += 1
        return {"train_return": float(np.mean(pays)) - 1.0, "train_matches": float(np.mean(matches)), **last}

    @torch.no_grad()
    def evaluate(self, net, split: str, seed: int = 1234, per_draw: bool = False) -> dict:
        """Expected return per $1 ticket on a split. 4D: exact. TOTO: Monte Carlo with common random numbers."""
        net.eval()
        rows = self.idx[split]
        logits, _ = net(self.X[rows])
        if self.game == "fourd":
            pay = A.fourd_expected_payout(logits, self.winners[rows], self.prizes[rows])
            g = torch.Generator(device=self.device).manual_seed(seed)
            probs = logits.view(-1, 4, 10).softmax(-1)
            acts = torch.multinomial(probs.reshape(-1, 10), 256, replacement=True, generator=g).view(-1, 4, 256).transpose(1, 2)
            _, best = A.fourd_payout(acts, self.winners[rows], self.prizes[rows])
            match = best.float().mean(1)
        else:
            g = torch.Generator(device=self.device).manual_seed(seed)
            m = PBT["eval_tickets_toto"]
            u = torch.rand(logits.shape[0], m, logits.shape[1], device=self.device, generator=g).clamp_min(1e-12)
            acts = (logits.unsqueeze(1) - torch.log(-torch.log(u))).topk(6, dim=-1).indices
            p, k = A.toto_payout(acts, self.win[rows], self.add[rows], self.shares[rows])
            # Groups 1-4 (rare, large): exact chance x share. Groups 5-7 (common, fixed $50/$25/$10): Monte Carlo.
            has_add = (acts == self.add[rows].view(-1, 1, 1)).any(-1)
            common = torch.where(((k == 4) & ~has_add) | (k == 3), p, torch.zeros_like(p))   # Groups 5, 6, 7
            ps = A.toto_set_prob(logits, self.rare_sets[split])                              # (D, 889)
            g = self.rare_groups
            rare = sum(self.shares[rows][:, gg].double() * ps[:, g == gg].sum(-1) for gg in (1, 2, 3, 4))
            pay, match = (common.mean(1).double() + rare).float(), k.float().mean(1)
        ent = (A.toto_entropy if self.game == "toto" else A.fourd_entropy)(logits).mean().item()
        out = {"return": pay.mean().item() - 1.0, "matches": match.mean().item(), "entropy": ent}
        if per_draw:
            out["per_draw"] = (pay - 1.0).cpu().numpy()
            out["per_draw_matches"] = match.cpu().numpy()
        return out

    def random_baseline(self, split: str) -> dict:
        rows = self.D.split[split]
        pay = envs.toto_random_payout(self.D, rows) if self.game == "toto" else envs.fourd_random_payout(self.D, rows)
        match = 6 * 6 / 49 if self.game == "toto" else None
        if self.game == "fourd":  # E[max digits in place vs 23 winners] for a uniform number
            from analysis.picks import FOURD_BEST_PMF
            match = float(sum(k * p for k, p in enumerate(FOURD_BEST_PMF)))
        return {"return": float(pay.mean()) - 1.0, "matches": match, "per_draw": pay - 1.0}


def bootstrap_ci(x: np.ndarray, n: int = 5000, seed: int = 0) -> list[float]:
    rng = np.random.default_rng(seed)
    means = x[rng.integers(0, len(x), (n, len(x)))].mean(1)
    return [float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975))]


def write_json(path: Path, obj) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, path)


def run(game: str, hours: float | None, rounds: int | None, seed: int = 0) -> Path:
    device = "cuda" if torch.cuda.is_available() else "cpu"
    T = Trainer(game, device, seed)
    D = T.D
    rng = T.rng
    pop = [Worker(i, sample_hp(rng), T.n_items, T.n_feat, device) for i in range(PBT["population"])]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    out_path, model_path = OUT_DIR / f"{game}.json", MODEL_DIR / f"rl_{game}_best.pt"
    base_val = T.random_baseline("val")
    started = time.time()
    budget = hours * 3600 if hours else float("inf")
    doc = {
        "game": game, "status": "running", "device": torch.cuda.get_device_name(0) if device == "cuda" else "cpu",
        "started": datetime.now(timezone.utc).isoformat(timespec="seconds"), "budget_hours": hours,
        "space": SPACE, "fixed": FIXED, "pbt": PBT, "features": D.feature_names,
        "data": {k: {"draws": int(len(v)), "from": D.dates[v[0]], "to": D.dates[v[-1]]} for k, v in D.split.items()},
        "baseline": {"val_return": base_val["return"], "matches": base_val["matches"]},
        "rounds": [], "events": [], "best": None,
    }
    best_val, r = -float("inf"), 0
    log.info("%s: %d train / %d val / %d test draws on %s; random val return %.4f", game, len(D.split["train"]),
             len(D.split["val"]), len(D.split["test"]), doc["device"], base_val["return"])
    while (rounds is None or r < rounds) and time.time() - started < budget:
        r += 1
        rows = []
        for w in pop:
            tr = T.train_round(w)
            ev = T.evaluate(w.net, "val")
            w.last = ev["return"]
            # agents below the entropy floor (with 2% slack) can't be copied or kept as the best checkpoint
            w.ok = ev["entropy"] >= 0.98 * FIXED["entropy_floor"] * A.MAX_ENTROPY[game]
            w.fit = ev["return"] if w.ok else ev["return"] - 1e6
            rows.append({"w": w.id, "updates": w.updates, "val_return": ev["return"], "val_matches": ev["matches"],
                         "entropy": ev["entropy"], "above_floor": w.ok, **{k: round(v, 6) for k, v in tr.items()},
                         "hp": {k: (round(v, 8) if isinstance(v, float) else v) for k, v in w.hp.items()}})
            if w.ok and ev["return"] > best_val:
                best_val = ev["return"]
                torch.save({"state": w.net.state_dict(), "hp": w.hp, "game": game, "n_items": T.n_items,
                            "n_feat": T.n_feat, "round": r, "worker": w.id, "lineage": w.lineage}, model_path)
                doc["best"] = {"round": r, "worker": w.id, "val_return": best_val, "val_matches": ev["matches"],
                               "hp": dict(w.hp), "lineage": list(w.lineage)}
        # exploit / explore
        if r >= PBT["min_rounds_before_exploit"]:
            ranked = sorted(pop, key=lambda w: w.fit)
            n = max(1, int(len(pop) * PBT["truncation"]))
            for loser in ranked[:n]:
                winner = rng.choice(ranked[-n:])
                new_hp = perturb(winner.hp, rng)
                doc["events"].append({"round": r, "elapsed_h": (time.time() - started) / 3600, "worker": loser.id,
                                      "from": winner.id, "loser_val": loser.last, "winner_val": winner.last,
                                      "hp": {k: (round(v, 8) if isinstance(v, float) else v) for k, v in new_hp.items()}})
                loser.copy_from(winner, new_hp, T.n_items, T.n_feat, device)
        elapsed = time.time() - started
        doc["rounds"].append({"round": r, "elapsed_h": elapsed / 3600, "workers": rows})
        doc["elapsed_h"] = elapsed / 3600
        if r % 5 == 0 or r <= 3:
            write_json(out_path, doc)
            vals = [x["val_return"] for x in rows]
            log.info("%s round %d (%.2fh): val return best %.4f mean %.4f (random %.4f), best so far %.4f",
                     game, r, elapsed / 3600, max(vals), float(np.mean(vals)), base_val["return"], best_val)

    return finalize(T, doc, model_path, out_path, pop, started)


def finalize(T: "Trainer", doc: dict, model_path: Path, out_path: Path, pop: list, started: float | None) -> Path:
    """Held-out test, once, for the best-by-validation checkpoint (and the final population when it is still in memory)."""
    game, D, device = doc["game"], T.D, T.device
    ck = torch.load(model_path, map_location=device)
    best = A.Policy(T.n_items, T.n_feat, ck["hp"]["hidden"], ck["hp"]["layers"]).to(device)
    best.load_state_dict(ck["state"])
    final = {}
    for split in ("val", "test"):
        ev = T.evaluate(best, split, per_draw=True)
        rb = T.random_baseline(split)
        diff = ev["per_draw"] - rb["per_draw"]
        final[split] = {"agent_return": ev["return"], "random_return": rb["return"],
                        "agent_matches": ev["matches"], "random_matches": rb["matches"],
                        "agent_ci": bootstrap_ci(ev["per_draw"]), "diff_ci": bootstrap_ci(diff),
                        "draws": int(len(diff)), "entropy": ev["entropy"],
                        "cumulative_agent": np.cumsum(ev["per_draw"]).round(3).tolist(),
                        "cumulative_random": np.cumsum(rb["per_draw"]).round(3).tolist(),
                        "dates": [D.dates[i] for i in D.split[split]]}
    final["population_test"] = [{"w": w.id, "val_return": w.last, "test_return": T.evaluate(w.net, "test")["return"]} for w in pop]
    # what the best agent would play next draw, and how far its policy is from uniform
    with torch.no_grad():
        best.eval()
        logits, _ = best(torch.tensor(D.next_feats, device=device).unsqueeze(0))
        if game == "toto":
            p = logits.softmax(-1)[0].cpu().numpy()
            final["next_pick"] = sorted((np.argsort(-p)[:6] + 1).tolist())
            final["item_probs"] = p.round(6).tolist()
        else:
            p = logits.view(4, 10).softmax(-1).cpu().numpy()
            final["next_pick"] = "".join(str(int(d)) for d in p.argmax(1))
            final["item_probs"] = p.round(6).tolist()
    final["next_draw_after"] = D.dates[-1]
    doc["final"] = final
    doc["status"] = "finished"
    doc["finished"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if started is not None:
        doc["elapsed_h"] = (time.time() - started) / 3600
    write_json(out_path, doc)
    log.info("%s finished: test return agent %.4f vs random %.4f (diff 95%% CI %s)", game, final["test"]["agent_return"],
             final["test"]["random_return"], final["test"]["diff_ci"])
    return out_path


def finalize_saved(game: str, seed: int = 0) -> Path:
    """Finish a run that was cut short: test the saved best checkpoint. The last population is gone, so no population test."""
    device = "cuda" if torch.cuda.is_available() else "cpu"
    out_path, model_path = OUT_DIR / f"{game}.json", MODEL_DIR / f"rl_{game}_best.pt"
    doc = json.loads(out_path.read_text(encoding="utf-8"))
    doc["interrupted"] = True
    log.info("%s: finalizing an interrupted run (%.2fh of %s, %d rounds)", game, doc.get("elapsed_h", 0), doc.get("budget_hours"), len(doc["rounds"]))
    return finalize(Trainer(game, device, seed), doc, model_path, out_path, [], None)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--game", choices=["toto", "fourd"], required=True)
    p.add_argument("--hours", type=float, help="wall-clock training budget")
    p.add_argument("--rounds", type=int, help="stop after this many PBT rounds (smoke tests)")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--finalize", action="store_true", help="only test the saved best checkpoint of an interrupted run")
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if args.finalize:
        finalize_saved(args.game, args.seed)
        return
    if not args.hours and not args.rounds:
        p.error("give --hours or --rounds")
    run(args.game, args.hours, args.rounds, args.seed)


if __name__ == "__main__":
    main()
