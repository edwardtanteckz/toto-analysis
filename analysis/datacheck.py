"""Data checks run before the verdict is computed.

Each rule returns the draws that break it. If any rule fails for a game, that game's verdict is not updated
("Not updated: data check failed") and the daily job reports the rule and the draw.

Rules (both games unless noted):
  range       TOTO numbers are 1-49; 4D numbers are exactly 4 digits
  repeats     a TOTO draw has 6 different main numbers and an additional number that is not one of them
  count       a 4D draw has 1 first, 1 second, 1 third, 10 starter and 10 consolation numbers
  duplicates  no draw date appears twice
  order       draw dates increase with the draw number
  gaps        every draw number in the covered range is present (the official draw number is the count)
  age         the latest draw is no older than MAX_AGE_DAYS
"""
from __future__ import annotations

import re
from collections import Counter
from datetime import date

MAX_AGE_DAYS = 10  # TOTO draws twice a week and 4D three times; holidays rarely add more than a few days
FOURD_COUNTS = {"first": 1, "second": 1, "third": 1, "starter": 10, "consolation": 10}


def _fail(rule: str, draws: list[int], text: str) -> dict:
    return {"rule": rule, "draws": draws[:20], "n": len(draws), "text": text}


def _common(game: str, rows: list[dict], today: date | None) -> list[dict]:
    out = []
    dates = Counter(r["draw_date"] for r in rows)
    dup = [r["draw_no"] for r in rows if dates[r["draw_date"]] > 1]
    if dup:
        out.append(_fail("duplicates", dup, f"{game}: draw date used by more than one draw"))
    order = [b["draw_no"] for a, b in zip(rows, rows[1:]) if b["draw_date"] <= a["draw_date"]]
    if order:
        out.append(_fail("order", order, f"{game}: draw date not after the previous draw's"))
    nos = [r["draw_no"] for r in rows]
    if nos:
        missing = sorted(set(range(nos[0], nos[-1] + 1)) - set(nos))
        if missing:
            out.append(_fail("gaps", missing, f"{game}: draw numbers missing from the covered range"))
    if today is not None and rows:
        age = (today - date.fromisoformat(rows[-1]["draw_date"])).days
        if age > MAX_AGE_DAYS:
            out.append(_fail("age", [rows[-1]["draw_no"]], f"{game}: latest draw is {age} days old"))
    return out


def check_toto(draws: list[dict], today: date | None = None) -> list[dict]:
    """draws: rows with draw_no, draw_date, n1..n6, additional, in draw order."""
    out = []
    bad_range, bad_rep = [], []
    for d in draws:
        main = [d[f"n{i}"] for i in range(1, 7)]
        allnums = main + [d["additional"]]
        if not all(isinstance(n, int) and 1 <= n <= 49 for n in allnums):
            bad_range.append(d["draw_no"])
        if len(set(main)) != 6 or d["additional"] in main:
            bad_rep.append(d["draw_no"])
    if bad_range:
        out.append(_fail("range", bad_range, "TOTO: number outside 1-49"))
    if bad_rep:
        out.append(_fail("repeats", bad_rep, "TOTO: repeated number in a draw"))
    return out + _common("TOTO", draws, today)


def check_fourd(draws: list[dict], today: date | None = None) -> list[dict]:
    """draws: rows with draw_no, draw_date and numbers [(category, "NNNN"), ...], in draw order."""
    out = []
    bad_len, bad_count = [], []
    for d in draws:
        if not all(isinstance(n, str) and re.fullmatch(r"\d{4}", n) for _, n in d["numbers"]):
            bad_len.append(d["draw_no"])
        if Counter(c for c, _ in d["numbers"]) != Counter(FOURD_COUNTS):
            bad_count.append(d["draw_no"])
    if bad_len:
        out.append(_fail("range", bad_len, "4D: winning number is not exactly 4 digits"))
    if bad_count:
        out.append(_fail("count", bad_count, "4D: draw does not have 1+1+1+10+10 winning numbers"))
    return out + _common("4D", draws, today)


def summary(failures: list[dict]) -> str:
    """One line per failed rule, naming the rule and the first draws that break it."""
    return "; ".join(f"{f['text']} (rule '{f['rule']}', draw {', '.join(map(str, f['draws'][:3]))}"
                     f"{' and more' if f['n'] > 3 else ''})" for f in failures)
