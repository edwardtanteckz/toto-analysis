"""Post-draw results alert (Telegram/Slack), sent at 10pm Singapore time after every TOTO and 4D draw.

The message shows the draw's results and how the stored picks did, then the usual upcoming-draw
content (next TOTO draw, estimated jackpot, picks for the next TOTO and 4D draws).

    python -m jobs.results_alert                      # send for any draw in the last day not yet alerted
    python -m jobs.results_alert --dry-run            # print what would be sent, post nothing
    python -m jobs.results_alert --date 2026-12-06 --dry-run   # preview the alert for a past draw date
    python -m jobs.results_alert --date 2026-12-06 --force     # send it now (not recorded as sent)
    python -m jobs.results_alert --latest --force              # send the latest draw's alert now (testing)
"""
from __future__ import annotations

import argparse
import html
import json
import logging
import os
import sys
from datetime import date, datetime, time, timedelta

from analysis import picks, seals
from sgpools import db, notify, scraper

log = logging.getLogger("results_alert")

DRAW_TIME = time(18, 30)
ODDS_NOTE = (f"Odds per set: 1 in {picks.TOTO_ODDS:,} (same for every set). "
             "Anti-popular only means fewer people to share a win with.")
FOURD_ODDS_NOTE = (f"4D odds per number (Big bet): any prize 1 in {1 / picks.P_4D_ANY:.0f}, "
                   "1st prize 1 in 10,000 (same for every number).")

LOOKBACK_DAYS = 1      # a missed 10pm run is caught up by the next morning's run, not later
SEND_FROM = time(22, 0)  # tonight's results alert is never sent before 10pm Singapore time
FOURD_ORDER = "CASE category WHEN 'first' THEN 1 WHEN 'second' THEN 2 WHEN 'third' THEN 3 WHEN 'starter' THEN 4 ELSE 5 END, position"
CAT_LABEL = {"first": "1st prize", "second": "2nd prize", "third": "3rd prize", "starter": "Starter", "consolation": "Consolation"}


class Section:
    """One block of the message, rendered for both channels."""
    def __init__(self):
        self.slack: list[str] = []
        self.tg: list[str] = []

    def add(self, slack: str, tg: str) -> None:
        self.slack.append(slack)
        self.tg.append(tg)


def _scored_picks(conn, game: str, d: str) -> list[dict]:
    rows = conn.execute("SELECT * FROM picks WHERE game=? AND draw_date=? ORDER BY set_no", (game, d)).fetchall()
    return [dict(r, numbers=json.loads(r["numbers"]), result=json.loads(r["result"]) if r["result"] else None) for r in rows]


def toto_section(conn, d: str) -> Section | None:
    row = conn.execute("SELECT * FROM toto_draws WHERE draw_date=?", (d,)).fetchone()
    if row is None:
        return None
    win = [row[f"n{i}"] for i in range(1, 7)]
    add = row["additional"]
    when = f"{date.fromisoformat(d):%a, %d %b %Y}"
    url = scraper.TOTO_RESULT_URL.format(qs=scraper.draw_ref(row["draw_no"]).querystring)
    g1 = conn.execute("SELECT share_amount, winning_shares FROM toto_prizes WHERE draw_no=? AND prize_group=1",
                      (row["draw_no"],)).fetchone()
    if g1 and g1["winning_shares"]:
        g1_text = f"Group 1: {g1['winning_shares']} winning share(s) of ${g1['share_amount']:,}"
    elif row["group1_prize"]:
        g1_text = f"Group 1 prize ${row['group1_prize']:,}: no winner, it snowballs"
    else:
        g1_text = None

    s = Section()
    nums = " ".join(f"{n:02d}" for n in win)
    s.add(f":8ball: *TOTO results* - {when} (draw {row['draw_no']})\n`{nums}`  + additional `{add:02d}`",
          f"🎱 <b>TOTO results</b> - {html.escape(when)} (draw {row['draw_no']})\n<code>{nums}</code>  + additional <code>{add:02d}</code>")
    if g1_text:
        s.add(g1_text, html.escape(g1_text))

    sets = _scored_picks(conn, "toto", d)
    if not sets:
        s.add("_No picks were made for this draw._", "<i>No picks were made for this draw.</i>")
    else:
        s.add("*How the picks did*", "<b>How the picks did</b>")
        hits_total = 0
        for p in sets:
            r = p["result"] or {}
            m = r.get("matched", len(set(p["numbers"]) & set(win)))
            got_add = r.get("additional", add in p["numbers"])
            hits_total += m
            hit_nums = " ".join(f"*{n:02d}*" if n in win else f"{n:02d}" for n in p["numbers"])
            hit_nums_tg = " ".join(f"<b><u>{n:02d}</u></b>" if n in win else f"{n:02d}" for n in p["numbers"])
            verdict = f"{m}/6 matched" + (" + additional" if got_add else "")
            if r.get("group"):
                amt = f" ${r['amount']:,}" if r.get("amount") else ""
                verdict += f" 🎉 Group {r['group']}{amt}"
            s.add(f"{p['set_no']}. {hit_nums}  -> {verdict}  _{p['lens']}_",
                  f"{p['set_no']}. {hit_nums_tg}  → {html.escape(verdict)}  <i>{html.escape(p['lens'])}</i>")
        exp = len(sets) * 6 * 6 / 49
        note = f"{hits_total} winning numbers matched across {len(sets)} sets (a random set averages {exp:.1f})."
        s.add(f"_{note}_", f"<i>{html.escape(note)}</i>")
    s.add(f"<{url}|Full TOTO results>", f'<a href="{html.escape(url, quote=True)}">Full TOTO results</a>')
    return s


def fourd_section(conn, d: str) -> Section | None:
    row = conn.execute("SELECT * FROM fourd_draws WHERE draw_date=?", (d,)).fetchone()
    if row is None:
        return None
    winners = [(r["number"], r["category"]) for r in conn.execute(
        f"SELECT number, category FROM fourd_numbers WHERE draw_no=? ORDER BY {FOURD_ORDER}", (row["draw_no"],))]
    when = f"{date.fromisoformat(d):%a, %d %b %Y}"
    url = scraper.FOURD_RESULT_URL.format(qs=scraper.draw_ref(row["draw_no"]).querystring)

    s = Section()
    s.add(f":1234: *4D results* - {when} (draw {row['draw_no']})\n"
          f"1st `{row['first']}`   2nd `{row['second']}`   3rd `{row['third']}`",
          f"🔢 <b>4D results</b> - {html.escape(when)} (draw {row['draw_no']})\n"
          f"1st <code>{row['first']}</code>   2nd <code>{row['second']}</code>   3rd <code>{row['third']}</code>")

    sets = _scored_picks(conn, "fourd", d)
    if not sets:
        s.add("_No picks were made for this draw._", "<i>No picks were made for this draw.</i>")
    else:
        s.add("*How the picks did* (checked against all 23 winning numbers)",
              "<b>How the picks did</b> (checked against all 23 winning numbers)")
        won = 0
        for p in sets:
            n = p["numbers"]
            cat = next((c for w, c in winners if w == n), None)
            best, closest, ccat = picks.fourd_near_miss(n, winners)
            if cat:
                won += 1
                verdict = f"🎉 {CAT_LABEL[cat]}! (${picks.FOURD_BIG[cat]:,} per $1 Big bet)"
            else:
                verdict = f"no prize; closest {best}/4 digits vs {closest} ({CAT_LABEL.get(ccat, ccat)})"
            s.add(f"{p['set_no']}. `{n}`  -> {verdict}  _{p['lens']}_",
                  f"{p['set_no']}. <code>{n}</code>  → {html.escape(verdict)}  <i>{html.escape(p['lens'])}</i>")
        summary = (f"{won} of {len(sets)} picks won a prize." if won else
                   f"None of the {len(sets)} picks won (each has a 1 in {1 / picks.P_4D_ANY:.0f} chance).")
        s.add(f"_{summary}_", f"<i>{html.escape(summary)}</i>")
    s.add(f"<{url}|Full 4D results (starter + consolation)>",
          f'<a href="{html.escape(url, quote=True)}">Full 4D results (starter + consolation)</a>')
    return s


def report_url() -> str | None:
    """Public EDA report: REPORT_URL if set, else the repo's GitHub Pages URL when running on Actions."""
    notify.load_env()
    if os.environ.get("REPORT_URL"):
        return os.environ["REPORT_URL"]
    repo = os.environ.get("GITHUB_REPOSITORY")  # "owner/name", set by GitHub Actions
    if repo and "/" in repo:
        owner, name = repo.split("/", 1)
        return f"https://{owner.lower()}.github.io/{name}/"
    return None


def seal_note(game: str, d: date) -> str | None:
    """The start of the picks' seal: a second dated copy, kept by whoever receives the alert."""
    rec = seals.current(seals.load()).get((game, d.isoformat()))
    return f"Seal: {rec['sha256'][:16]}" if rec else None


def upcoming_message(nxt: scraper.NextToto | None, sets: list[dict] | None = None,
                     fourd: tuple[date, list[dict]] | None = None) -> notify.Message:
    """The upcoming-draw part of the alert: next TOTO draw and estimated prize, then the picks and their seals."""
    if nxt is None:  # right after a TOTO draw, before Singapore Pools publishes the next estimate
        slack = ":8ball: *Next TOTO draw:* date and estimated prize not published yet"
        tg = "🎱 <b>Next TOTO draw:</b> date and estimated prize not published yet"
    else:
        prize = f"${nxt.est_jackpot:,}" if nxt.est_jackpot else (nxt.raw_jackpot or "n/a")
        when = f"{nxt.draw_date:%a, %d %b %Y}, 6.30pm"
        slack = f":8ball: *TOTO draw coming up*\n*Draw date:* {when}\n*Est. Group 1 (grand) prize:* {prize}"
        tg = (f"🎱 <b>TOTO draw coming up</b>\n<b>Draw date:</b> {html.escape(when)}\n"
              f"<b>Est. Group 1 (grand) prize:</b> {html.escape(prize)}")
    if sets:
        nums = lambda s: " ".join(f"{n:02d}" for n in s["numbers"])
        slack += "\n\n*Picks for this draw*\n" + "\n".join(
            f"{s['set_no']}. `{nums(s)}`  _{s['lens']}_" for s in sets) + f"\n_{ODDS_NOTE}_"
        tg += "\n\n<b>Picks for this draw</b>\n" + "\n".join(
            f"{s['set_no']}. <code>{nums(s)}</code>  <i>{html.escape(s['lens'])}</i>" for s in sets) + f"\n<i>{html.escape(ODDS_NOTE)}</i>"
        note = seal_note("toto", nxt.draw_date) if nxt else None
        if note:
            slack += f"\n_{note}_"
            tg += f"\n<i>{note}</i>"
    if fourd and fourd[1]:
        d, fsets = fourd
        fwhen = f"{d:%a, %d %b %Y}, 6.30pm"
        slack += f"\n\n:1234: *4D picks* for {fwhen}\n" + "\n".join(
            f"{s['set_no']}. `{s['numbers']}`  _{s['lens']}_" for s in fsets) + f"\n_{FOURD_ODDS_NOTE}_"
        tg += f"\n\n🔢 <b>4D picks</b> for {html.escape(fwhen)}\n" + "\n".join(
            f"{s['set_no']}. <code>{html.escape(s['numbers'])}</code>  <i>{html.escape(s['lens'])}</i>" for s in fsets) + \
            f"\n<i>{html.escape(FOURD_ODDS_NOTE)}</i>"
        note = seal_note("fourd", d)
        if note:
            slack += f"\n_{note}_"
            tg += f"\n<i>{note}</i>"
    url = report_url()
    if url:
        slack += f"\n\n<{url}|:bar_chart: Open Toto Analyzer>"
        tg += f'\n\n📊 <a href="{html.escape(url, quote=True)}">Open Toto Analyzer</a>'
    return notify.Message(slack=slack, telegram=tg)


def build_message(conn, d: str, now: datetime, seal: bool = True) -> notify.Message | None:
    sections = [s for s in (toto_section(conn, d), fourd_section(conn, d)) if s]
    if not sections:
        return None
    slack = "\n\n".join("\n".join(s.slack) for s in sections)
    tg = "\n\n".join("\n".join(s.tg) for s in sections)

    # Then the usual upcoming-draw content (next TOTO draw + jackpot + picks for the next draws).
    upcoming = None
    try:
        nxt = scraper.fetch_next_toto()
        if nxt.draw_date > now.date() or (nxt.draw_date == now.date() and now.time() < DRAW_TIME):
            picks.ensure(conn, "toto", nxt.draw_date)
            sets = picks.get_picks(conn, "toto", nxt.draw_date)
        else:
            nxt, sets = None, None  # Singapore Pools hasn't published the next draw's estimate yet
        fourd_date = picks.next_fourd_date(now)
        picks.ensure(conn, "fourd", fourd_date)
        if seal:
            for problem in seals.seal_next(conn)[1]:
                log.error("pick seals: %s", problem)
        upcoming = upcoming_message(nxt, sets, (fourd_date, picks.get_picks(conn, "fourd", fourd_date)))
    except Exception:
        log.exception("could not build the upcoming-draw part; sending results only")
    if upcoming:
        slack += "\n\n────────────\n" + upcoming.slack
        tg += "\n\n────────────\n" + upcoming.telegram
    else:
        url = report_url()
        if url:
            slack += f"\n\n<{url}|:bar_chart: Open Toto Analyzer>"
            tg += f'\n\n📊 <a href="{html.escape(url, quote=True)}">Open Toto Analyzer</a>'
    return notify.Message(slack=slack, telegram=tg)


def pending_dates(conn, now: datetime) -> list[str]:
    """Draw dates (TOTO or 4D) from the last LOOKBACK_DAYS that have results but no alert yet.

    Tonight's draw is held until SEND_FROM (10pm), so the alert always arrives at the same time
    even when GitHub starts a delayed morning run in the evening. Earlier dates are sent at once
    (a missed 10pm alert goes out with the next morning's run)."""
    today = now.date()
    since = (today - timedelta(days=LOOKBACK_DAYS)).isoformat()
    dates = {r[0] for t in ("toto_draws", "fourd_draws")
             for r in conn.execute(f"SELECT draw_date FROM {t} WHERE draw_date BETWEEN ? AND ?", (since, today.isoformat()))}
    sent = {r[0] for r in conn.execute("SELECT draw_date FROM result_alerts")}
    held = {today.isoformat()} if now.time() < SEND_FROM else set()
    if held & (dates - sent):
        log.info("holding the results alert for tonight's draw until %s", SEND_FROM.strftime("%H:%M"))
    return sorted(dates - sent - held)


def run(dry_run: bool = False, force: bool = False, for_date: date | None = None, now: datetime | None = None) -> int:
    """Send results alerts. Returns how many were (or, in dry-run, would be) sent."""
    now = now or datetime.now()
    conn = db.connect()
    try:
        picks.score_past(conn)  # make sure tonight's picks are scored before reporting them
        dates = [for_date.isoformat()] if for_date else pending_dates(conn, now)
        n, failed = 0, []
        for d in dates:
            msg = build_message(conn, d, now, seal=not dry_run)
            if msg is None:
                log.info("no results in the DB for %s yet", d)
                continue
            if dry_run:
                print(f"--- Results alert for {d} (channels: {notify.channels() or 'none'}) ---\n"
                      f"--- Telegram ---\n{msg.telegram}\n--- Slack ---\n{msg.slack}\n")
                n += 1
                continue
            sent_to, missed = notify.send(msg)
            failed += missed
            if not force:
                with conn:
                    conn.execute("INSERT OR REPLACE INTO result_alerts VALUES (?,?,?)", (d, db.now(), msg.telegram))
            log.info("results alert for %s sent via %s", d, ", ".join(sent_to))
            n += 1
        if not dates:
            log.info("no new draw results to alert")
        elif not dry_run:
            for problem in seals.stamp_new():       # picks first made here are sealed here too
                log.error("pick seals: %s", problem)
        if failed:      # the alert is recorded as sent, so the channels that got it do not get it again
            raise RuntimeError("the results alert did not reach " + "; ".join(failed))
        return n
    finally:
        conn.close()


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dry-run", action="store_true", help="print the message, send nothing")
    p.add_argument("--force", action="store_true", help="send even if already sent (with --date: not recorded)")
    p.add_argument("--date", type=date.fromisoformat, help="draw date to report (YYYY-MM-DD); default: new draws")
    p.add_argument("--latest", action="store_true", help="report the most recent draw date in the DB")
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # emoji in previews on Windows consoles
    if args.latest:
        conn = db.connect()
        try:
            args.date = date.fromisoformat(conn.execute(
                "SELECT MAX(d) FROM (SELECT MAX(draw_date) d FROM toto_draws UNION SELECT MAX(draw_date) FROM fourd_draws)").fetchone()[0])
        finally:
            conn.close()
    run(dry_run=args.dry_run, force=args.force, for_date=args.date)


if __name__ == "__main__":
    main()
