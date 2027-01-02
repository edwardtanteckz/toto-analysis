"""The scheduled job (GitHub Actions, several times a day; run_daily.sh starts it).

Update the database, score and make picks, seal them, rebuild the pages that changed, and send the results alert after
every TOTO and 4D draw (from 10pm; a missed one goes out next morning). It joins the two services: core does the work,
web builds the pages. One step failing never stops the next; all problems go out in one alert at the
end, each at most once a day.
"""
from __future__ import annotations

import logging
import traceback
from contextlib import contextmanager
from datetime import date

from analysis import picks, seals
from jobs import results_alert, update_db
from sgpools import db, notify
from toto_core import interface as core
from website import build, deep

log = logging.getLogger("daily")


class Job:
    def __init__(self):
        self.errors: list[str] = []
        self.added: dict[str, int] = {}      # new draws per game
        self.changed = False                 # new draws, picks or seals: the pages are out of date

    @contextmanager
    def step(self, name: str):
        """Log and collect a failure, then carry on with the next step."""
        try:
            yield
        except Exception:
            log.exception("%s failed", name)
            self.errors.append(f"{name} failed:\n" + traceback.format_exc(limit=2))

    @staticmethod
    def newest() -> dict[str, str | None]:
        """The last stored draw per game. Pages that miss it are behind: their build failed in an earlier run."""
        with db.session() as conn:
            return db.newest_dates(conn)

    def run(self) -> list[str]:
        with self.step("Database update"):
            self.added, unread = update_db.update()
            self.errors += unread
            self.changed = any(self.added.values())
        with self.step("Picks"), db.session() as conn:
            picks.score_past(conn)
            _, new = picks.ensure_next(conn)
            self.changed |= new
        # A seal or timestamp problem is reported but never stops the picks or the pages.
        with self.step("Sealing the picks"), db.session() as conn:
            sealed, problems = seals.run(conn)
            self.changed |= sealed
            self.errors += [f"Pick seals: {p}" for p in problems]
        with self.step("Page build"):
            if self.changed or build.missing(build.DAILY_PAGES) or build.behind(self.newest()):
                self.errors += core.problems(build.daily_pages())
        with self.step("Deep tests"):
            if any(self.added.values()) or build.missing([deep.PAGE]) or deep.behind(self.newest()):
                deep.build()
        # The 10pm results alert also carries the next TOTO draw, its estimated prize and the picks. It can make and
        # seal those picks itself, when Singapore Pools announces the draw between the two steps.
        before = len(seals.load())
        with self.step("Results alert"):
            results_alert.run()
        if len(seals.load()) != before:
            with self.step("Page build after the alert"):
                build.daily_pages()
        return self.errors


def report(errors: list[str]) -> None:
    """Send the problems that were not already sent today. If the database can't tell, send them all."""
    today, new = f"{date.today()}", errors
    try:
        with db.session() as conn:
            new = db.unreported(conn, errors, today)
    except Exception:
        log.exception("could not look up which problems were already reported")
    if not new:
        log.info("%d problem(s) already reported today", len(errors))
        return
    notify.send_text("⚠️ TOTO daily job had errors:\n" + "\n".join(new)[:2500])
    with db.session() as conn:
        db.record_reported(conn, new, today)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    errors = Job().run()
    if errors:
        try:
            report(errors)
        except Exception:
            log.exception("could not post failure notice")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
