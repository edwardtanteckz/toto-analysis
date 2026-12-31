"""The verdict tests month by month: each test re-run on all draws up to the end of each past month.

This is what the bars on the Fairness page show. It is a re-run of today's tests on past data, not the record of
past verdicts (that is data/verdicts.jsonl, which starts on the day the first verdict was recorded).

A finished month never changes unless its draws or the tests change, so results are kept in data/test_history.json
and only missing months are computed: a few seconds once a month, about three minutes from scratch. The newest
month is not computed here; it uses the current verdict's own p-values, so the last bar always matches the table.

    python -m analysis.history    # fill in any missing months
"""
from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path

from analysis import stats, verdict

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "test_history.json"
MONTHS = 24
SIMS = 2000
ANALYSE = {"toto": stats.analyse_toto, "fourd": stats.analyse_fourd}
log = logging.getLogger("history")


def code_key(sims: int = SIMS) -> str:
    """Changes when the tests, the verdict's test list or the number of simulations change."""
    h = hashlib.sha256((ROOT / "analysis" / "stats.py").read_bytes())
    h.update(json.dumps([verdict.VERDICT_TESTS, sims], sort_keys=True).encode())
    return h.hexdigest()[:16]


def last_months(draws: list[dict], n: int = MONTHS) -> list[str]:
    """The n calendar months ending with the latest draw's month, oldest first, from the first draw's month on."""
    y, m = map(int, draws[-1]["draw_date"][:7].split("-"))
    out = []
    for _ in range(n):
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    first = draws[0]["draw_date"][:7]
    return [x for x in reversed(out) if x >= first]


def run(draws: dict[str, list[dict]], current: dict[str, dict], path: Path = OUT, write: bool = True,
        sims: int = SIMS, months: int = MONTHS) -> dict[str, list[dict]]:
    """game -> [{"month", "n", "tests": [{"id", "p", "p_adj", "flagged"}]}], oldest first. `current` holds this
    run's verdict records; a newest month without tests (failed data check) is left out."""
    saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    key = code_key(sims)
    cache = saved.get("games", {}) if saved.get("code_key") == key else {}
    out, keep = {}, {}
    for game in verdict.GAMES:
        ds, rows, keep[game] = draws[game], [], {}
        span = last_months(ds, months)
        for month in span[:-1]:
            sub = [d for d in ds if d["draw_date"][:7] <= month]
            dh = verdict.data_hash(game, sub)
            hit = cache.get(game, {}).get(month)
            if not hit or hit["data_hash"] != dh:
                log.info("%s: re-running the verdict tests up to %s (%d draws)", game, month, len(sub))
                by_id = {t["id"]: t["p"] for t in ANALYSE[game](sub, sims)["tests"]}
                hit = {"data_hash": dh, "n": len(sub),
                       "p": {i: round(float(by_id[i]), 6) for i in verdict.VERDICT_TESTS[game]}}
            keep[game][month] = hit
            ids = verdict.VERDICT_TESTS[game]  # the same order whether cached or just computed
            ps = [hit["p"][i] for i in ids]
            rows.append({"month": month, "n": hit["n"],
                         "tests": [{"id": i, "p": p, "p_adj": a, "flagged": a < verdict.ALPHA}
                                   for i, p, a in zip(ids, ps, verdict.adjust(ps))]})
        rec = current[game]
        if rec["tests"]:
            rows.append({"month": span[-1], "n": rec["draws"]["n"],
                         "tests": [{k: t[k] for k in ("id", "p", "p_adj", "flagged")} for t in rec["tests"]]})
        out[game] = rows
    if write:
        path.write_text(json.dumps({"code_key": key, "sims": sims, "games": keep}, indent=0, sort_keys=True) + "\n",
                        encoding="utf-8")
    return out


def main() -> None:
    from sgpools import db
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    conn = db.connect()
    try:
        draws = {"toto": stats.load_toto(conn), "fourd": stats.load_fourd(conn)}
    finally:
        conn.close()
    records = verdict.load_history()
    current = {g: verdict.last_record(g, records) or {"tests": [], "draws": {}} for g in verdict.GAMES}
    for g, rows in run(draws, current).items():
        print(g, len(rows), "months,", sum(t["flagged"] for r in rows for t in r["tests"]), "flagged results")


if __name__ == "__main__":
    main()
