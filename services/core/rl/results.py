"""The training results of the RL agents, from the JSON logs rl/train.py writes (no torch needed, works mid-run)."""
from __future__ import annotations

import json

from toto_core.paths import DATA

LOG_DIR = DATA / "rl"
MAX_POINTS = 400        # rounds kept per chart series (evenly spaced, always incl. the last)
METRICS = ["val_return", "val_matches", "entropy", "train_return", "train_matches", "policy_loss", "value_loss",
           "approx_kl", "clip_frac", "grad_norm"]


def training_results() -> dict[str, dict]:
    """game -> its training run, thinned for charts. Empty without logs: they are not in the repository."""
    logs = {g: LOG_DIR / f"{g}.json" for g in ("toto", "fourd")}
    return {g: _compact(json.loads(p.read_text(encoding="utf-8"))) for g, p in logs.items() if p.exists()}


def _compact(doc: dict) -> dict:
    rounds = doc.get("rounds", [])
    # best validation return so far, over every round (before thinning)
    best, best_curve = float("-inf"), []
    for r in rounds:
        best = max(best, max(w["val_return"] for w in r["workers"]))
        best_curve.append(best)
    keep = list(range(len(rounds)))
    if len(keep) > MAX_POINTS:
        step = len(keep) / MAX_POINTS
        keep = sorted({int(i * step) for i in range(MAX_POINTS)} | {len(rounds) - 1})
    wids = [w["w"] for w in rounds[0]["workers"]] if rounds else []
    series = {"t": [rounds[i]["elapsed_h"] for i in keep], "round": [rounds[i]["round"] for i in keep],
              "best": [best_curve[i] for i in keep], "workers": wids, "m": {}, "hp": {}}
    for m in METRICS:
        series["m"][m] = [[next(w[m] for w in rounds[i]["workers"] if w["w"] == wid) for wid in wids] for i in keep]
    for k in doc["space"]:
        series["hp"][k] = [[next(w["hp"][k] for w in rounds[i]["workers"] if w["w"] == wid) for wid in wids] for i in keep]
    out = {k: v for k, v in doc.items() if k not in ("rounds", "events")}
    out["n_rounds"] = len(rounds)
    out["n_events"] = len(doc.get("events", []))
    out["events"] = doc.get("events", [])[-60:]
    out["series"] = series
    return out
