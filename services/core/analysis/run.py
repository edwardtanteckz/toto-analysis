"""Everything the analyzer and fairness pages show, worked out in one go so the pages always agree.

It also keeps the records: the verdict in data/verdicts.jsonl when it changed, the verdict tests' false-alarm rate
(data/calibration.json) and the monthly test history (data/test_history.json).

The draw explorer has a filter (all data / current year / current month across all years), so each game is analysed
once per filter scope. "Current" is today in Singapore.
"""
from __future__ import annotations

import logging
from datetime import date

from analysis import calibration, datacheck, history, odds, parallel, picks, stats, verdict
from sgpools import db

MIN_SCOPE_DRAWS = 12  # below this a scope's tests are meaningless (e.g. early January); the filter disables it
ANALYSE = {"toto": stats.analyse_toto, "fourd": stats.analyse_fourd}
log = logging.getLogger("analysis")


def scopes(draws: list[dict], today: date) -> dict[str, list[dict]]:
    """The draws behind each choice of the explorer's filter."""
    return {
        "all": draws,
        "year": [d for d in draws if int(d["draw_date"][:4]) == today.year],
        "month": [d for d in draws if int(d["draw_date"][5:7]) == today.month],
    }


def fairness(sims: int = stats.MC_SIMS, record: bool = True) -> dict:
    """Run the analysis. record=False (previews, tests) leaves the files in data/ untouched."""
    with db.session() as conn:
        draws = {"toto": stats.load_toto(conn), "fourd": stats.load_fourd(conn)}
        picks_data, odds_data = picks.report_data(conn), odds.odds_data(conn)
    if not all(draws.values()):
        raise SystemExit(db.EMPTY)
    today = verdict.sg_now().date()
    checks = {"toto": datacheck.check_toto(draws["toto"], today), "fourd": datacheck.check_fourd(draws["fourd"], today)}
    for g, fails in checks.items():
        if fails:
            log.error("%s data check failed: %s", g, datacheck.summary(fails))

    log.info("analysing %d TOTO and %d 4D draws (%d simulations per scope)", len(draws["toto"]), len(draws["fourd"]), sims)
    subsets = {g: scopes(ds, today) for g, ds in draws.items()}
    jobs = {f"{g}/{name}": (ANALYSE[g], sub, sims) for g, subs in subsets.items() for name, sub in subs.items()
            if len(sub) >= MIN_SCOPE_DRAWS}
    jobs["calibration"] = (calibration.run, {g: len(ds) for g, ds in draws.items()}, None, calibration.OUT, record)
    done = parallel.run(jobs)
    results = {g: {name: done.get(f"{g}/{name}", {"n_draws": len(sub), "too_few": True}) for name, sub in subs.items()}
               for g, subs in subsets.items()}
    tests = {g: results[g]["all"].get("tests") for g in draws}
    for g in draws:  # mark the tests that count toward the verdict (all-data scope only)
        for t in tests[g] or []:
            t["verdict_test"] = t["id"] in verdict.VERDICT_TESTS[g]

    vres = verdict.update({g: {"draws": draws[g], "tests": tests[g], "check": checks[g]} for g in draws}, write=record)
    return {
        "today": today, "sims": sims, "min_draws": MIN_SCOPE_DRAWS, "checks": checks, "scopes": results,
        "verdict": vres, "calibration": done["calibration"], "history": history.run(draws, vres["current"], write=record),
        "names": {g: {t["id"]: t["name"] for t in tests[g] or []} for g in draws},
        "rows": {"toto": stats.toto_rows(draws["toto"]), "fourd": stats.fourd_rows(draws["fourd"])},
        "fourd_by_time": stats.fourd_by_time(draws["fourd"]), "picks": picks_data, "odds": odds_data,
    }


def problems(results: dict) -> list[str]:
    """What the daily job must report: failed data checks and a false-alarm rate outside its tolerance."""
    out = [f"Data check failed, {g} verdict not updated: {datacheck.summary(fails)}" for g, fails in results["checks"].items() if fails]
    cal = results["calibration"].get("latest", {})
    if cal and not cal.get("ok"):
        bad = [f"{g}: {t['id']} {t['raw']:.1%}" for g, r in cal["games"].items() for t in r["false_alarm"] if not t["ok"]]
        out.append("False-alarm check failed (rate outside its tolerance on fair data): " + ", ".join(bad or ["whole verdict"]))
    return out
