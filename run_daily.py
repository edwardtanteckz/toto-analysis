#!/usr/bin/env python3
"""Scheduled job (GitHub Actions or launchd), mornings and 10pm SGT: update DB, score/generate picks, rebuild the
EDA report, and send the post-draw results alert after every TOTO/4D draw (a missed 10pm alert goes out next morning)."""
from __future__ import annotations

import logging
import traceback

import eda_report
import results_alert
import update_db
from analysis import picks
from sgpools import db, notify

log = logging.getLogger("run_daily")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    errors = []

    added = {}
    try:
        added = update_db.update()
    except Exception:
        log.exception("DB update failed")
        errors.append("DB update failed:\n" + traceback.format_exc(limit=2))

    new_picks = False
    try:
        conn = db.connect()
        try:
            picks.score_past(conn)
            _, new_picks = picks.ensure_next(conn)
        finally:
            conn.close()
    except Exception:
        log.exception("picks failed")
        errors.append("Picks failed:\n" + traceback.format_exc(limit=2))

    try:
        if any(added.values()) or new_picks or not eda_report.REPORT_PATH.exists():
            eda_report.build()
    except Exception:
        log.exception("report build failed")
        errors.append("Report build failed:\n" + traceback.format_exc(limit=2))

    # The pre-draw TOTO alert (toto_alert.py) is no longer scheduled: the 10pm results alert after
    # every draw already carries the next TOTO draw, its estimated prize and the picks.
    try:
        results_alert.run()
    except Exception:
        log.exception("results alert failed")
        errors.append("Results alert failed:\n" + traceback.format_exc(limit=2))

    if errors:
        try:
            notify.send_text("⚠️ TOTO daily job had errors:\n" + "\n".join(errors)[:2500])
        except Exception:
            log.exception("could not post failure notice")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
