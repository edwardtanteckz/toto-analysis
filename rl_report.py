#!/usr/bin/env python3
"""Build reports/rl.html: results of the RL agent's training (data/rl/<game>.json) and how the model works.

Reads only the JSON logs written by train_rl.py (no torch needed), so it also works mid-run.

    python rl_report.py          # build
    python rl_report.py --open   # build and open
"""
from __future__ import annotations

import argparse
import json
import logging
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
LOG_DIR = ROOT / "data" / "rl"
REPORT_PATH = ROOT / "reports" / "rl.html"
MAX_POINTS = 400        # rounds kept per chart series (evenly spaced, always incl. the last)
METRICS = ["val_return", "val_matches", "entropy", "train_return", "train_matches", "policy_loss", "value_loss",
           "approx_kl", "clip_frac", "grad_norm"]
log = logging.getLogger("rl_report")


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


def build(out: Path = REPORT_PATH) -> Path:
    games = {}
    for g in ("toto", "fourd"):
        p = LOG_DIR / f"{g}.json"
        if p.exists():
            games[g] = _compact(json.loads(p.read_text(encoding="utf-8")))
    if not games:
        raise SystemExit("No training logs in data/rl/ - run train_rl.py first.")
    payload = json.dumps(games, separators=(",", ":")).replace("</", "<\\/")
    html = (WEB / "rl_template.html").read_text(encoding="utf-8")
    html = (html.replace("__BASE_CSS__", (WEB / "base.css").read_text(encoding="utf-8"))
                .replace("__CHARTS_JS__", (WEB / "charts.js").read_text(encoding="utf-8"))
                .replace("__RL_JS__", (WEB / "rl.js").read_text(encoding="utf-8"))
                .replace("__GENERATED__", datetime.now().strftime("%d %b %Y %H:%M"))
                .replace("__DATA__", payload))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    log.info("wrote %s (%.0f KB) for %s", out, out.stat().st_size / 1024, ", ".join(games))
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--open", action="store_true")
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    path = build()
    if args.open:
        import webbrowser
        webbrowser.open(path.as_uri())


if __name__ == "__main__":
    main()
