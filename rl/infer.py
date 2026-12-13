"""Run the trained RL agent with numpy only (no torch), so the daily workflow can add its pick.

train_rl.py saves torch checkpoints to models/rl_<game>_best.pt (git-ignored). `python -m rl.infer --export`
converts them to models/rl_<game>.npz (committed), with a summary of the training result.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import date
from pathlib import Path

import numpy as np
from scipy.special import erf

from rl import envs

ROOT = Path(__file__).resolve().parent.parent
MODEL_DIR = ROOT / "models"


def npz_path(game: str) -> Path:
    return MODEL_DIR / f"rl_{game}.npz"


def export(game: str) -> Path:
    import torch  # only needed to convert
    ck = torch.load(MODEL_DIR / f"rl_{game}_best.pt", map_location="cpu")
    arrays = {k: v.numpy() for k, v in ck["state"].items()}
    meta = {"game": game, "hp": ck["hp"], "round": ck["round"], "worker": ck["worker"]}
    log = ROOT / "data" / "rl" / f"{game}.json"
    if log.exists():
        doc = json.loads(log.read_text(encoding="utf-8"))
        f = doc.get("final") or {}
        meta.update({"trained": doc.get("finished") or doc.get("started"), "hours": round(doc.get("elapsed_h", 0), 2),
                     "val_return": (doc.get("best") or {}).get("val_return"),
                     "test_return": (f.get("test") or {}).get("agent_return"),
                     "test_random": (f.get("test") or {}).get("random_return")})
    out = npz_path(game)
    np.savez_compressed(out, meta=np.array(json.dumps(meta)), **arrays)
    return out


def _layer_norm(h, w, b, eps=1e-5):
    mu = h.mean(-1, keepdims=True)
    var = h.var(-1, keepdims=True)
    return (h - mu) / np.sqrt(var + eps) * w + b


def logits(W: dict, x: np.ndarray) -> np.ndarray:
    """x (n_items, n_feat) -> logits (n_items,): the same forward pass as rl.agent.Policy."""
    emb = W["emb.weight"]
    h = np.concatenate([x, emb], -1).astype(np.float64)
    i = 0
    while f"body.{i}.weight" in W:
        h = h @ W[f"body.{i}.weight"].T + W[f"body.{i}.bias"]
        h = _layer_norm(h, W[f"body.{i + 1}.weight"], W[f"body.{i + 1}.bias"])
        h = 0.5 * h * (1 + erf(h / np.sqrt(2)))  # exact GELU
        i += 3
    return (h @ W["logit.weight"].T + W["logit.bias"]).squeeze(-1)


def load(game: str) -> tuple[dict, dict] | None:
    p = npz_path(game)
    if not p.exists():
        return None
    z = np.load(p)
    W = {k: z[k] for k in z.files if k != "meta"}
    return W, json.loads(str(z["meta"]))


def state_for(D: envs.GameData, draw_date: date) -> np.ndarray:
    """Features from the draws strictly before draw_date."""
    iso = draw_date.isoformat()
    for i, d in enumerate(D.dates):
        if d >= iso:
            return D.feats[i]
    return D.next_feats


def pick(conn: sqlite3.Connection, game: str, draw_date: date) -> dict | None:
    """The agent's most likely ticket for draw_date, or None if no exported model exists."""
    got = load(game)
    if got is None:
        return None
    W, meta = got
    D = envs.load(conn, game)
    lg = logits(W, state_for(D, draw_date))
    if game == "toto":
        p = np.exp(lg - lg.max()); p /= p.sum()
        nums = sorted(int(i) + 1 for i in np.argsort(-p, kind="stable")[:6])
        return {"numbers": nums, "probs": p, "meta": meta}
    p = np.exp(lg.reshape(4, 10) - lg.reshape(4, 10).max(1, keepdims=True)); p /= p.sum(1, keepdims=True)
    return {"numbers": "".join(str(int(d)) for d in p.argmax(1)), "probs": p, "meta": meta}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--export", action="store_true", help="convert the torch checkpoints to models/rl_<game>.npz")
    args = ap.parse_args()
    if args.export:
        for g in ("toto", "fourd"):
            print("wrote", export(g))


if __name__ == "__main__":
    main()
