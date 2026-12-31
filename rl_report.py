#!/usr/bin/env python3
"""Build the RL agent pages: reports/rl-results.html (training results) and rl-model.html (how the model works).

Reads only the JSON logs written by train_rl.py (no torch needed), so it also works mid-run. Without the logs (they
are not in the repo) it keeps the results already in the built page and only rebuilds the page around them.

    python rl_report.py          # build
    python rl_report.py --open   # build and open
"""
from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

import report_pages

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
LOG_DIR = ROOT / "data" / "rl"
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


def build(out_dir: Path = report_pages.REPORTS) -> list[Path]:
    games = {}
    for g in ("toto", "fourd"):
        p = LOG_DIR / f"{g}.json"
        if p.exists():
            games[g] = _compact(json.loads(p.read_text(encoding="utf-8")))
    payload = json.dumps(games, separators=(",", ":")).replace("</", "<\\/") if games else report_pages.embedded_data("rl-results")
    if not payload:
        raise SystemExit("No training logs in data/rl/ and no built page to reuse - run train_rl.py first.")
    if not games:
        log.info("no training logs in data/rl/: keeping the results already in %s", report_pages.FILE["rl-results"])
    template = (WEB / "rl_template.html").read_text(encoding="utf-8")
    js = (WEB / "rl.js").read_text(encoding="utf-8")
    outs = []
    for page in ("rl-results", "rl-model"):
        out = report_pages.write(page, report_pages.render(report_pages.only_page(template, page), page, payload, js), out_dir)
        log.info("wrote %s (%.0f KB) for %s", out, out.stat().st_size / 1024, ", ".join(json.loads(payload)))
        outs.append(out)
    return outs


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--open", action="store_true")
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    paths = build()
    if args.open:
        import webbrowser
        webbrowser.open(paths[0].as_uri())


if __name__ == "__main__":
    main()
