#!/usr/bin/env python3
"""Build reports/eda.html: runs the randomness analysis and embeds it in a WebGL report.

The EDA tab has a filter (all data / current year / current month across all years), so every
analysis is run once per filter scope. "Current" is the build date in Singapore time.
"""
from __future__ import annotations

import argparse
import json
import logging
import math
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from analysis import picks, stats
from sgpools import db

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
REPORT_PATH = ROOT / "reports" / "eda.html"
MIN_SCOPE_DRAWS = 12  # below this a scope's tests are meaningless (e.g. early January); the filter disables it
log = logging.getLogger("eda_report")


def _clean(o):
    """Make NaN/inf JSON-safe."""
    if isinstance(o, float):
        return None if math.isnan(o) or math.isinf(o) else round(o, 6)
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    return o


def sg_today() -> date:
    return (datetime.now(timezone.utc) + timedelta(hours=8)).date()


def scoped(game: str, draws: list[dict], analyse, sims: int, today: date) -> dict:
    """Run one game's analysis for each filter scope."""
    subsets = {
        "all": draws,
        "year": [d for d in draws if int(d["draw_date"][:4]) == today.year],
        "month": [d for d in draws if int(d["draw_date"][5:7]) == today.month],
    }
    out = {}
    for name, sub in subsets.items():
        if len(sub) < MIN_SCOPE_DRAWS:
            out[name] = {"n_draws": len(sub), "too_few": True}
            continue
        t = time.perf_counter()
        out[name] = analyse(sub, sims)
        log.info("%s/%s: %d draws analysed in %.1fs", game, name, len(sub), time.perf_counter() - t)
    return out


def build(sims: int = stats.MC_SIMS, out: Path = REPORT_PATH) -> Path:
    conn = db.connect()
    try:
        toto, fourd = stats.load_toto(conn), stats.load_fourd(conn)
        picks_data = picks.report_data(conn)
    finally:
        conn.close()
    if not toto or not fourd:
        raise SystemExit("DB is empty - run `python update_db.py --backfill-years 2` first.")
    today = sg_today()
    log.info("analysing %d TOTO and %d 4D draws (%d simulations per scope)", len(toto), len(fourd), sims)
    data = _clean({
        "scope": {"year": today.year, "month": today.month, "min_draws": MIN_SCOPE_DRAWS},
        "toto": {"draws": stats.toto_rows(toto), "scopes": scoped("toto", toto, stats.analyse_toto, sims, today)},
        "fourd": {"draws": stats.fourd_rows(fourd), **stats.fourd_by_time(fourd),
                  "scopes": scoped("4d", fourd, stats.analyse_fourd, sims, today)},
        "mc_sims": sims, "picks": picks_data,
    })

    html = (WEB / "template.html").read_text(encoding="utf-8")
    payload = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    html = (html.replace("__BASE_CSS__", (WEB / "base.css").read_text(encoding="utf-8"))
                .replace("__CHARTS_JS__", (WEB / "charts.js").read_text(encoding="utf-8"))
                .replace("__APP_JS__", (WEB / "app.js").read_text(encoding="utf-8"))
                .replace("__GENERATED__", datetime.now().strftime("%d %b %Y %H:%M"))
                .replace("__DATA__", payload))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    log.info("wrote %s (%.0f KB)", out, out.stat().st_size / 1024)
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--sims", type=int, default=stats.MC_SIMS, help="Monte Carlo simulations per scope (default 10000)")
    p.add_argument("--open", action="store_true", help="open the report in the browser")
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    path = build(args.sims)
    if args.open:
        import webbrowser
        webbrowser.open(path.as_uri())


if __name__ == "__main__":
    main()
