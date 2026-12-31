"""Run every deep test on both games. Each section seeds its own random generator, so running them side by side gives
the same results as one after another."""
from __future__ import annotations

import logging

from analysis import parallel, stats, winners
from analysis.deep import betting, bits, calendar_cn, distinguisher, exact, prng
from sgpools import db

FULL = {"sims": 2000, "reps": 100, "perms": 500}
QUICK = {"sims": 300, "reps": 20, "perms": 100}
log = logging.getLogger("deep")

SECTIONS = [  # key, title, one-line question
    ("bits", "Bit tests (NIST SP 800-22)", "Turned into fair bits, do the results pass the standard battery for random number generators?"),
    ("exact", "Lottery-exact tests", "Do pairs, triples, order statistics and carry-over between draws match the exact model?"),
    ("ml", "ML distinguisher", "Can a neural network tell the real history from simulated fair histories?"),
    ("betting", "Betting agents", "Can any learning agent grow its money betting on the next draw at fair odds?"),
    ("prng", "Software-generator forensics", "Do the results look like the output of a pseudorandom number generator?"),
    ("calendar", "Chinese calendar and stars", "Do the numbers drawn depend on the lunar date, zodiac, elements or star of the day?"),
]


def winner_counts() -> dict | None:
    """TOTO winner counts per prize group against expected (a few seconds)."""
    with db.session() as conn:
        return winners.from_db(conn)


def deep_tests(quick: bool = False) -> dict:
    """Everything on the deep tests page: about a minute, or a few seconds with quick (fewer simulations)."""
    with db.session() as conn:
        draws = {"toto": stats.load_toto(conn), "fourd": stats.load_fourd(conn)}
    if not all(draws.values()):
        raise SystemExit(db.EMPTY)
    n = QUICK if quick else FULL
    log.info("deep tests on %d TOTO and %d 4D draws (%s)", len(draws["toto"]), len(draws["fourd"]), "quick" if quick else "full")
    calendar = calendar_cn.available()
    if not calendar:
        log.warning("lunar_python is not installed: skipping the Chinese calendar section (pip install -r requirements.txt)")
    jobs = {"toto/winners": (winner_counts,)}
    for g, ds in draws.items():
        per_game = {"ml": (distinguisher, n["reps"]), "calendar": (calendar_cn, n["perms"]), "exact": (exact, n["sims"]),
                    "betting": (betting,), "prng": (prng,)}
        for key, (module, *size) in per_game.items():
            if key != "calendar" or calendar:
                jobs[f"{g}/{key}"] = (module.analyse_toto if g == "toto" else module.analyse_fourd, ds, *size)
        jobs[f"{g}/bits"] = (bits.analyse, g, ds)
    done = parallel.run(jobs)
    out = {}
    for g, ds in draws.items():
        out[g] = {"n_draws": len(ds), "first_date": ds[0]["draw_date"], "last_date": ds[-1]["draw_date"],
                  **{key: done.get(f"{g}/{key}") for key, *_ in SECTIONS}}
        out[g]["summary"] = summarise(out[g])
    out["toto"]["winners"] = done["toto/winners"]
    return out | {"settings": n, "quick": quick}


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
