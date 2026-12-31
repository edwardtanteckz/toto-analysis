#!/usr/bin/env python3
"""Build reports/deep.html: the deep randomness tests (an add-on to the EDA page).

Six sections per game, all in analysis/deep/:
  bit tests (NIST SP 800-22 style) · lottery-exact tests (pairs, triples, order statistics) ·
  ML distinguisher · betting agents (anytime-valid) · software-generator forensics · Chinese calendar and stars
and, for TOTO, the winner counts per prize group (analysis/winners.py), which look at the tickets and not the draw.

    python deep_report.py            # full build (about 2 minutes)
    python deep_report.py --quick    # fewer simulations, for a preview (about 30 seconds)
    python deep_report.py --restyle  # only redraw the page around its stored tests (refreshes the winner counts)
    python deep_report.py --open
"""
from __future__ import annotations

import argparse
import json
import logging
import time
from pathlib import Path

import report_pages
from analysis import stats, winners
from analysis.deep import betting, bits, calendar_cn, distinguisher, exact, prng
from eda_report import _clean
from sgpools import db

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
PAGE = "deep"
FULL = {"sims": 2000, "reps": 100, "perms": 500}
QUICK = {"sims": 300, "reps": 20, "perms": 100}
log = logging.getLogger("deep_report")

SECTIONS = [  # key, title, one-line question
    ("bits", "Bit tests (NIST SP 800-22)", "Turned into fair bits, do the results pass the standard battery for random number generators?"),
    ("exact", "Lottery-exact tests", "Do pairs, triples, order statistics and carry-over between draws match the exact model?"),
    ("ml", "ML distinguisher", "Can a neural network tell the real history from simulated fair histories?"),
    ("betting", "Betting agents", "Can any learning agent grow its money betting on the next draw at fair odds?"),
    ("prng", "Software-generator forensics", "Do the results look like the output of a pseudorandom number generator?"),
    ("calendar", "Chinese calendar and stars", "Do the numbers drawn depend on the lunar date, zodiac, elements or star of the day?"),
]


def _timed(name, fn, *a, **k):
    t = time.perf_counter()
    out = fn(*a, **k)
    log.info("%s done in %.1fs", name, time.perf_counter() - t)
    return out


def analyse(game: str, draws: list[dict], n: dict) -> dict:
    toto = game == "toto"
    out = {
        "n_draws": len(draws), "first_date": draws[0]["draw_date"], "last_date": draws[-1]["draw_date"],
        "bits": _timed(f"{game}/bits", bits.analyse, game, draws),
        "exact": _timed(f"{game}/exact", exact.analyse_toto if toto else exact.analyse_fourd, draws, n["sims"]),
        "ml": _timed(f"{game}/ml", distinguisher.analyse_toto if toto else distinguisher.analyse_fourd, draws, n["reps"]),
        "betting": _timed(f"{game}/betting", betting.analyse_toto if toto else betting.analyse_fourd, draws),
        "prng": _timed(f"{game}/prng", prng.analyse_toto if toto else prng.analyse_fourd, draws),
    }
    if calendar_cn.available():
        out["calendar"] = _timed(f"{game}/calendar", calendar_cn.analyse_toto if toto else calendar_cn.analyse_fourd, draws, n["perms"])
    else:
        log.warning("lunar_python is not installed - skipping the Chinese calendar section (pip install -r requirements.txt)")
        out["calendar"] = None
    out["summary"] = summarise(out)
    return out


def summarise(res: dict) -> dict:
    """One row per section, and one Benjamini-Hochberg correction across every p-value on the page
    (each test's q_bh and verdict are replaced by the page-wide values)."""
    ps, owners, rows = [], [], []
    for key, title, question in SECTIONS:
        sec = res.get(key)
        if not sec:
            rows.append({"key": key, "title": title, "question": question, "skipped": True})
            continue
        targets = [sec] if key in ("ml", "betting") else [t for t in sec["tests"] if t["p"] is not None]
        rows.append({"key": key, "title": title, "question": question, "tests": len(targets),
                     "raw_005": sum(t["p"] < 0.05 for t in targets), "span": (len(ps), len(ps) + len(targets))})
        ps += [t["p"] for t in targets]
        owners += targets
    q = stats.bh_adjust(ps)
    for t, qi in zip(owners, q):
        t["q_bh"], t["ok"] = qi, qi >= 0.05
    for r in rows:
        if "span" in r:
            a, b = r.pop("span")
            r["flagged"] = sum(x < 0.05 for x in q[a:b])
            r["min_q"] = min(q[a:b])
    cal = res.get("calendar")
    if cal:
        by_id = {t["id"]: t["q_bh"] for t in cal["tests"]}
        for f in cal["features"]:
            f["q_num"], f["q_sum"] = by_id[f"{f['key']}:num"], by_id[f"{f['key']}:sum"]
        cal["n_flagged"] = sum(t["ok"] is False for t in cal["tests"])
    return {"sections": rows, "n_tests": len(ps), "raw_005": sum(x < 0.05 for x in ps),
            "expected_false_alarms": 0.05 * len(ps), "flagged": sum(x < 0.05 for x in q)}


def _write(payload: str, out_dir: Path) -> list[Path]:
    html = report_pages.render((WEB / "deep_template.html").read_text(encoding="utf-8"), PAGE, payload,
                               (WEB / "deep.js").read_text(encoding="utf-8"))
    out = report_pages.write(PAGE, html, out_dir)
    log.info("wrote %s (%.0f KB)", out, out.stat().st_size / 1024)
    return [out]


def restyle(out_dir: Path = report_pages.REPORTS) -> list[Path]:
    """Rebuild the page around the test results already in it (after a design change). Only the winner counts,
    which take seconds, are worked out again."""
    payload = report_pages.embedded_data(PAGE, out_dir)
    if not payload:
        raise SystemExit("No built deep tests page to restyle - run without --restyle.")
    data = json.loads(payload)
    data["toto"]["winners"] = _winners()
    return _write(_payload(data), out_dir)


def _winners() -> dict | None:
    conn = db.connect()
    try:
        return _clean(_timed("toto/winners", winners.from_db, conn))
    finally:
        conn.close()


def _payload(data: dict) -> str:
    return json.dumps(data, separators=(",", ":"), default=_np).replace("</", "<\\/")


def build(quick: bool = False, out_dir: Path = report_pages.REPORTS) -> list[Path]:
    conn = db.connect()
    try:
        toto, fourd = stats.load_toto(conn), stats.load_fourd(conn)
    finally:
        conn.close()
    if not toto or not fourd:
        raise SystemExit("DB is empty - run `python update_db.py --backfill-years 2` first.")
    n = QUICK if quick else FULL
    log.info("deep tests on %d TOTO and %d 4D draws (%s)", len(toto), len(fourd), "quick" if quick else "full")
    data = _clean({"toto": analyse("toto", toto, n), "fourd": analyse("fourd", fourd, n), "settings": n, "quick": quick})
    data["toto"]["winners"] = _winners()
    return _write(_payload(data), out_dir)


def _np(o):
    """numpy scalars that slipped through."""
    import numpy as np
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return float(o)
    if isinstance(o, np.bool_):
        return bool(o)
    raise TypeError(type(o))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--quick", action="store_true", help="fewer simulations (preview)")
    p.add_argument("--restyle", action="store_true", help="only rebuild the page around its current results")
    p.add_argument("--open", action="store_true", help="open the page in the browser")
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    paths = restyle() if args.restyle else build(args.quick)
    if args.open:
        import webbrowser
        webbrowser.open(paths[0].as_uri())


if __name__ == "__main__":
    main()
