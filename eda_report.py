#!/usr/bin/env python3
"""Build the analyzer pages: reports/index.html (the Fairness home page) with verdict.html, methods.html and odds.html
(see trust_pages.py), and picks.html (next draw and results), luck.html (picks ledger) and eda.html (draw explorer).
Each build also records the verdict in data/verdicts.jsonl when it changed, checks the verdict tests' false-alarm rate
(analysis/calibration.py) and fills in the monthly test history (analysis/history.py).

The last three share web/template.html; each page keeps only its own sections (see report_pages.py for the shared
header). The draw explorer has a filter (all data / current year / current month across all years), so every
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

import feeds
import report_pages
import trust_pages
from analysis import calibration, datacheck, history, picks, stats, verdict
from sgpools import db

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
ANALYZER_PAGES = ("picks", "luck", "eda")
TRUST_PAGES = ("home", "verdict", "methods", "odds")
LAST: dict = {}  # the latest build's data checks, verdict and calibration (read by run_daily)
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


def build(sims: int = stats.MC_SIMS, out_dir: Path = report_pages.REPORTS, record: bool = True) -> list[Path]:
    """Build the analyzer and fairness pages. record=False (previews, tests) leaves data/verdicts.jsonl,
    data/calibration.json and data/test_history.json untouched."""
    conn = db.connect()
    try:
        toto, fourd = stats.load_toto(conn), stats.load_fourd(conn)
        picks_data = picks.report_data(conn)
        odds = trust_pages.odds_data(conn)
    finally:
        conn.close()
    if not toto or not fourd:
        raise SystemExit("DB is empty - run `python update_db.py --backfill-years 2` first.")
    today = sg_today()
    checks = {"toto": datacheck.check_toto(toto, today), "fourd": datacheck.check_fourd(fourd, today)}
    for g, fails in checks.items():
        if fails:
            log.error("%s data check failed: %s", g, datacheck.summary(fails))
    log.info("analysing %d TOTO and %d 4D draws (%d simulations per scope)", len(toto), len(fourd), sims)
    scopes = {"toto": scoped("toto", toto, stats.analyse_toto, sims, today),
              "fourd": scoped("4d", fourd, stats.analyse_fourd, sims, today)}
    for g, sc in scopes.items():  # mark the tests that count toward the verdict (all-data scope only)
        for t in sc["all"].get("tests", []):
            t["verdict_test"] = t["id"] in verdict.VERDICT_TESTS[g]
    vres = verdict.update({g: {"draws": d, "tests": scopes[g]["all"].get("tests"), "check": checks[g]}
                           for g, d in (("toto", toto), ("fourd", fourd))}, write=record)
    cal = calibration.run({"toto": len(toto), "fourd": len(fourd)}, write=record)
    hist = history.run({"toto": toto, "fourd": fourd}, vres["current"], write=record)
    LAST.clear()
    LAST.update(checks=checks, verdict=vres, calibration=cal)
    data = _clean({
        "scope": {"year": today.year, "month": today.month, "min_draws": MIN_SCOPE_DRAWS},
        "toto": {"draws": stats.toto_rows(toto), "scopes": scopes["toto"]},
        "fourd": {"draws": stats.fourd_rows(fourd), **stats.fourd_by_time(fourd), "scopes": scopes["fourd"]},
        "mc_sims": sims, "picks": picks_data,
        "returns": {"toto": odds["toto_return"], "fourd": odds["big_return"]},  # average paid back per $1 (4D: Big bet)
    })

    template = (WEB / "template.html").read_text(encoding="utf-8")
    payload = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    app_js = (WEB / "seals.js").read_text(encoding="utf-8") + (WEB / "app.js").read_text(encoding="utf-8")
    outs = []
    for page in ANALYZER_PAGES:
        html = report_pages.render(report_pages.only_page(template, page), page, payload, app_js)
        out = report_pages.write(page, html, out_dir)
        log.info("wrote %s (%.0f KB)", out, out.stat().st_size / 1024)
        outs.append(out)
    names = {g: {t["id"]: t["name"] for t in scopes[g]["all"].get("tests", [])} for g in scopes}
    outs += trust_pages.build(vres, cal, hist, odds, names, picks_data, out_dir)
    outs += feeds.build(vres, picks_data, out_dir)
    return outs


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--sims", type=int, default=stats.MC_SIMS, help="Monte Carlo simulations per scope (default 10000)")
    p.add_argument("--open", action="store_true", help="open the site in the browser")
    p.add_argument("--out", type=Path, default=report_pages.REPORTS, help="output folder (default reports/)")
    p.add_argument("--no-record", action="store_true", help="preview: don't write the verdict history, calibration or test history")
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    paths = build(args.sims, args.out, record=not args.no_record)
    if args.open:
        import webbrowser
        webbrowser.open((args.out / "index.html").resolve().as_uri())


if __name__ == "__main__":
    main()
