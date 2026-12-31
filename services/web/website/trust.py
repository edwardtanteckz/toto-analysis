"""The Fairness home page and the pages behind it, all server-rendered.

  index.html    the home page: today's verdict per game, two years of every verdict test, what the tests can catch
                and the latest entries of the verdict log
  verdict.html  the tests behind the verdict, the history of past verdicts and how reliable each test is
                (false-alarm rate and the smallest bias it would probably catch)
  methods.html  methods and limits: data, periods, the tests that count, the flag rule, how picks are kept,
                known gaps, how to report an error, and the dated method changes
  odds.html     odds by prize group and the average return per $1 ticket

Built from the same results as the other analyzer pages (website/build.py), so they always agree.
"""
from __future__ import annotations

import html
from datetime import date
from math import log10

from toto_core import interface as core
from toto_core.interface import LABEL, STATES
from website import feeds, shell

REPO = shell.REPO
PAGES = ("home", "verdict", "methods", "odds")
CODE = f"{REPO}/blob/main"
e = html.escape


def _p(x) -> str:
    if x is None:
        return "–"
    return "<0.0001" if x < 1e-4 else f"{x:.4f}" if x < 0.01 else f"{x:.3f}"


def _stat(x) -> str:
    return "–" if x is None else f"{x:.3f}" if abs(x) < 10 else f"{x:,.1f}"


OK_ICON = ('<svg viewBox="0 0 14 14" aria-hidden="true"><circle cx="7" cy="7" r="7" fill="var(--good-mark)"/><path d="M3.8 7.2 6 9.4l4.2-4.6" '
           'fill="none" stroke="#fff" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>')
ALERT_ICON = ('<svg viewBox="0 0 14 14" aria-hidden="true"><circle cx="7" cy="7" r="6.2" fill="none" stroke="currentColor" stroke-width="1.6"/>'
              '<path d="M7 3.8v3.7M7 9.8v.4" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>')


def _state(s: str) -> str:
    text = "No evidence" if s == "no_evidence" else STATES[s]
    return f'<span class="state {s}">{OK_ICON if s == "no_evidence" else ALERT_ICON}{e(text)}</span>'


def _result(flagged: bool) -> str:
    return (f'<span class="verdict flag">{ALERT_ICON}Unusual</span>' if flagged else
            f'<span class="verdict ok">{OK_ICON}Not unusual</span>')


def _when(iso: str) -> str:
    return f"{core.fmt_date(iso[:10])}, {iso[11:16]}"


def _head(title: str, lead: str) -> str:
    return f'<header class="page-head"><div><h1>{e(title)}</h1><p class="lead">{lead}</p></div></header>'


# ---------------------------------------------------------------- home page
# The verdict tests in plain words, for the home page. The verdict page keeps the statistical names.
PLAIN = {
    "chi2": ("All 49 numbers together", "Do the counts fit a fair draw?"),
    "max_count": ("Hottest number", "Is the most drawn number too frequent?"),
    "min_count": ("Coldest number", "Is the least drawn number too rare?"),
    "lag1": ("Carry-over", "Does a draw resemble the one before it?"),
    "gap_chi2": ("Gaps", "Are the waits between repeats normal?"),
    "ks_sum": ("Sum of six", "Do the totals fit a fair draw?"),
    "pos_chi2": ("Digits by position", "Is each digit equally common in each place?"),
    "max_dev": ("Largest digit gap", "Is any single digit too far from its share?"),
    "pattern": ("Digit pattern", "Are pairs and triples as common as expected?"),
    "repeats": ("Repeated numbers", "Do winning numbers come back too often?"),
    "runs_first": ("First prize order", "Do high and low first prizes alternate normally?"),
}
BAR_MAX = 3      # a bar is full height at p = 0.001 or less (10 ** -BAR_MAX)
BAR_PX = 36


def headline(current: dict) -> str:
    """The home page's one-line verdict. Never says the draws are proven fair."""
    by = {s: [LABEL[g] for g in core.GAMES if current[g]["state"] == s] for s in STATES}
    if by["evidence"]:
        return f"Evidence of bias in {' and '.join(by['evidence'])}"
    if by["watch"]:
        return f"Unusual result in {' and '.join(by['watch'])}, waiting to repeat"
    if by["not_updated"]:
        return f"{' and '.join(by['not_updated'])} not updated: data check failed"
    return "No evidence of bias in either game"


def _month(ym: str) -> str:
    return date.fromisoformat(ym + "-01").strftime("%b %Y")


def bar_height(p: float) -> int:
    """Taller = more unusual: the bar grows with -log10(p)."""
    return max(2, round(min(BAR_MAX, -log10(max(p, 1e-12))) / BAR_MAX * BAR_PX))


def _strip(game: str, tid: str, name: str, rows: list[dict]) -> str:
    """One test's months as bars, with the line a single test must cross to be flagged."""
    pts = [(r["month"], r["n"], next(t for t in r["tests"] if t["id"] == tid)) for r in rows]
    if not pts:
        return '<span class="muted">No history yet</span>'
    line = bar_height(core.ALPHA / (2 * len(core.VERDICT_TESTS[game])))
    flagged = sum(t["flagged"] for *_, t in pts)
    lo, hi = min(t["p"] for *_, t in pts), max(t["p"] for *_, t in pts)
    bars = "".join(
        f'<span class="{"hit" if t["flagged"] else "now" if i == len(pts) - 1 else ""}" '
        f'data-t="{_month(m)} · {e(name)} · {n:,} draws · p {_p(t["p"])}, adjusted {_p(t["p_adj"])}">'
        f'<i style="height:{bar_height(t["p"])}px"></i></span>' for i, (m, n, t) in enumerate(pts))
    return (f'<div class="strip" role="img" aria-label="{e(name)}: {len(pts)} months, p from {_p(lo)} to {_p(hi)}, '
            f'flagged in {flagged}">{bars}<b style="bottom:{line}px"></b></div>')


def _home_tests(game: str, rec: dict, rows: list[dict]) -> str:
    if not rec["tests"]:
        return f'<div class="card" id="{game}-tests"><h3>{LABEL[game]} tests</h3><p class="sub">No tests this run: {e(rec["check"])}</p></div>'
    span = f"{_month(rows[0]['month'])} to {_month(rows[-1]['month'])}" if rows else ""
    body = "".join(
        f'<tr><th scope="row">{e(PLAIN[t["id"]][0])}<span>{e(PLAIN[t["id"]][1])}</span></th>'
        f'<td>{_strip(game, t["id"], PLAIN[t["id"]][0], rows)}</td><td class="num" data-l="p">{_p(t["p"])}</td>'
        f'<td class="num" data-l="adjusted p">{_p(t["p_adj"])}</td><td>{_result(t["flagged"])}</td></tr>' for t in rec["tests"])
    ids = [t["id"] for t in rec["tests"]]
    months = "".join(
        f'<tr><th scope="row">{_month(r["month"])}</th><td class="num">{r["n"]:,}</td>'
        + "".join(f'<td class="num">{_p(next(t["p"] for t in r["tests"] if t["id"] == i))}</td>' for i in ids) + "</tr>"
        for r in reversed(rows))
    return (f'<div class="card tests-card" id="{game}-tests"><h3 class="tests-name">{LABEL[game]} tests, {span}</h3><div class="table-scroll tests-main"><table><thead><tr>'
            f'<th scope="col" style="width:36%">{LABEL[game]} tests</th><th scope="col" style="width:28%">{span}</th>'
            f'<th scope="col" class="num" style="width:10%">p</th><th scope="col" class="num" style="width:10%">Adjusted p</th>'
            f'<th scope="col" style="width:16%">Result</th></tr></thead><tbody>{body}</tbody></table></div>'
            f'<details><summary>Monthly p-values as a table</summary><div class="table-scroll"><table><thead><tr><th scope="col">Month</th>'
            f'<th scope="col" class="num">Draws</th>' + "".join(f'<th scope="col" class="num">{e(PLAIN[i][0])}</th>' for i in ids)
            + f'</tr></thead><tbody>{months}</tbody></table></div></details></div>')


def _game_card(game: str, rec: dict, next_date: str | None) -> str:
    d = rec["draws"]
    facts = [("Draws", f'{d["first_no"]} to {d["last_no"]}, {core.fmt_date(d["first_date"])} to {core.fmt_date(d["last_date"])}')]
    if rec["tests"]:
        t = min(rec["tests"], key=lambda t: (t["p_adj"], t["p"]))
        facts.append(("Closest test", f'{e(PLAIN[t["id"]][0])}, adjusted p {_p(t["p_adj"])}'))
    if next_date:
        facts.append(("Next draw", f'<span data-next="{game}">{core.fmt_date(next_date)}</span> · '
                                   f'<a href="picks.html#{"toto" if game == "toto" else "4d"}">see the picks</a>'))
    note = "" if rec["state"] == "no_evidence" else f'<p class="sub" style="margin-bottom:14px">{e(rec["sentence"])}</p>'
    return (f'<article class="card game"><div class="top"><h2>{LABEL[game]}</h2>{_state(rec["state"])}</div>'
            f'<div class="big">{d["n"]:,} <small>draws checked</small></div>{note}<dl class="facts">'
            + "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in facts) + "</dl></article>")


FLAW_PLAIN = {("toto", "heavy"): "TOTO: one number favoured", ("toto", "carry"): "TOTO: a number carried over",
              ("fourd", "digit"): "4D: one first digit favoured", ("fourd", "repeat"): "4D: a winning number repeated"}


def _catches(cal: dict | None) -> str:
    out = ['<article class="card"><h2>What these tests can catch</h2>']
    games = (cal or {}).get("games", {})
    rows = ""
    for (g, flaw), name in FLAW_PLAIN.items():
        f = games.get(g, {}).get("flaws", {}).get(flaw)
        if f:
            lv = f["detectable_family"]
            size = "not caught yet" if lv is None else f"{1 + lv:g}× as likely" if flaw in ("heavy", "digit") else f"in {lv:.0%} of draws"
            rows += f'<tr><th scope="row">{name}</th><td class="num"><b>{size}</b></td></tr>'
    if rows:
        out.append(f'<p class="sub">The smallest flaw caught in {cal["power"] * 10:g} of 10 simulations, with about as many draws as '
                   f'today. Anything smaller would probably go unnoticed.</p><div class="table-scroll"><table><tbody>{rows}</tbody></table></div>')
    else:
        out.append('<p class="sub">Not measured yet.</p>')
    latest = (cal or {}).get("latest", {}).get("games", {})
    if latest:
        limit = core.ALPHA / 2
        out.append('<div class="alarms">' + "".join(
            f'<div>{LABEL[g]} false alarms on fair draws<strong>{r["family_false_alarm"]:.1%} <small>of {limit:.1%} allowed</small></strong>'
            f'<span class="meter" aria-hidden="true"><i class="{"" if r["family_ok"] else "over"}" '
            f'style="width:{min(100, r["family_false_alarm"] / limit * 100):.0f}%"></i></span></div>' for g, r in latest.items()) + "</div>")
    return "".join(out) + "</article>"


def _log_items(vres: dict, limit: int) -> list[str]:
    """Verdicts, corrections and method changes together, newest first."""
    items = []
    for r in vres["history"]:
        text = r.get("change") or "Checked again with new draws."
        items.append((r["recorded_at"], f'<b>{LABEL[r["game"]]}: {e(STATES[r["state"]].lower())}.</b> {e(text)}'
                      f'<span class="ids">to draw {r["draws"]["last_no"]} · data {e(r["data_hash"][:8])} · code {e(r["code_version"][:7])}</span>'))
        for c in vres["corrections"].get(r["id"], []):
            items.append((c["recorded_at"], f'<b>{LABEL[r["game"]]}: correction to the verdict of {core.fmt_date(r["recorded_at"][:10])}.</b> {e(c["reason"])}'))
    items += [(c["date"], f'<b>Method {c["version"]} in use.</b> {e(c["text"])}') for c in core.METHOD_CHANGES]
    items.sort(key=lambda x: x[0], reverse=True)
    return [f'<li><span class="when">{core.fmt_date(t[:10])}</span><div>{body}</div></li>' for t, body in items[:limit]]


def home_page(vres: dict, cal: dict | None, hist: dict[str, list[dict]], picks_data: dict) -> str:
    cur = vres["current"]
    checked = max(r["recorded_at"] for r in cur.values())
    n_tests = sum(len(v) for v in core.VERDICT_TESTS.values())
    conf = core.CONFIRM_NEW_DRAWS
    cards = "".join(_game_card(g, cur[g], ((picks_data.get(g) or {}).get("next") or {}).get("date")) for g in core.GAMES)
    lead = (f'{n_tests} fixed tests run after every draw. An unusual result counts as evidence only if it is still unusual '
            f'{conf["toto"]} TOTO or {conf["fourd"]} 4D draws later. This page never says the draws are proven fair.')
    return f"""{_head(headline(cur), lead)}
<section class="games" aria-label="Verdict per game">{cards}</section>
<p class="muted">Verdict recorded {e(_when(checked))} SGT, by <a href="methods.html">fixed rules</a>.</p>
<section aria-label="Test history">
<div class="section-title section-row"><div><h2>Two years of every test</h2>
<p>Each bar is one month: the test re-run on all draws up to that month’s end. A taller bar is a more unusual result.
A bar over the dashed line would be flagged.</p></div>
<div class="legend"><span class="lg"><i class="lg-bar" style="--c:var(--mark)"></i>Month</span><span class="lg"><i class="lg-bar" style="--c:var(--text-1)"></i>Latest</span>
<span class="lg"><i class="lg-dash" style="--c:var(--warn-mark)"></i>Flag line</span></div></div>
<p class="readout" id="readout">Point at or tap a bar to read its month.</p>
{"".join(_home_tests(g, cur[g], hist[g]) for g in core.GAMES)}
<p class="muted">p is the chance of a result at least this unusual if the draws are fair. Adjusted p allows for running several tests at once.
Past months were re-run with today’s tests; the verdicts recorded at the time are in the <a href="verdict.html">verdict history</a>.</p>
</section>
<section class="games" style="margin-top:32px;align-items:start" aria-label="Reliability and log">
{_catches(cal)}
<article class="card"><h2>Verdict log</h2><p class="sub">Entries are only ever added. A mistake gets a correction beside it.</p>
<ol class="log">{"".join(_log_items(vres, 5))}</ol><a class="go" href="verdict.html">Full verdict history</a></article>
</section>"""


# ---------------------------------------------------------------- verdict page
def _tests_table(rec: dict) -> str:
    if not rec["tests"]:
        return f'<p class="muted">No tests this run: {e(rec["check"])}</p>'
    rows = "".join(
        f'<tr><td>{e(t["name"])}<div class="muted">{e(t["question"])}</div></td><td class="num">{_stat(t["stat"])}</td>'
        f'<td class="num">{_p(t["p"])}</td><td class="num">{_p(t["p_adj"])}</td><td>{_result(t["flagged"])}</td></tr>'
        for t in rec["tests"])
    return ('<div class="table-scroll"><table><thead><tr><th>Test</th><th class="num">Statistic</th><th class="num">p</th>'
            '<th class="num">Adjusted p</th><th>Result</th></tr></thead><tbody>' + rows + '</tbody></table></div>')


def _timeline(game: str, vres: dict) -> str:
    items = []
    for r in [r for r in vres["history"] if r["game"] == game][::-1]:
        fixes = "".join(f'<div class="fix"><b>Correction, {e(_when(c["recorded_at"]))}:</b> {e(c["reason"])}</div>'
                        for c in vres["corrections"].get(r["id"], []))
        why = f' {e(r["change"])}' if r.get("change") else ""
        items.append(
            f'<li id="{e(r["id"])}"><span class="when">{core.fmt_date(r["recorded_at"][:10])}<br>{r["recorded_at"][11:16]}</span>'
            f'<div>{_state(r["state"])}<div style="margin-top:6px">{e(r["sentence"])}{why}</div>'
            f'<span class="ids">draws {r["draws"]["first_no"]} to {r["draws"]["last_no"]} · method {r["method_version"]} · '
            f'code {e(r["code_version"])} · data {e(r["data_hash"])} · id {e(r["id"])}</span>{fixes}</div></li>')
    return f'<ol class="log">{"".join(items)}</ol>' if items else '<p class="muted">No verdicts recorded yet.</p>'


def _level(game: str, flaw: str, lv) -> str:
    """A flaw size as readers see it: heavy ball / favoured digit as a multiple, the others as a probability."""
    mult = flaw in ("heavy", "digit")
    if lv is None:
        top = core.FLAW_LEVELS[game][flaw][-1]
        return f"not caught even at {1 + top:g}×" if mult else f"not caught even at {top:.0%}"
    return f"{1 + lv:g}×" if mult else f"{lv:.0%}"


def _calibration(game: str, cal: dict | None, names: dict[str, str]) -> str:
    if not cal or game not in cal.get("games", {}):
        return '<p class="muted">Not measured yet: run <code>python -m analysis.calibration --full</code>.</p>'
    g, latest = cal["games"][game], cal.get("latest", {}).get("games", {}).get(game)
    fa = latest or g
    label = lambda i: e(names.get(i, i))  # noqa: E731
    lo, hi = fa["tolerance"]
    rows = "".join(
        f'<tr><td>{label(t["id"])}</td><td class="num">{t["raw"]:.1%}</td>'
        f'<td class="{"ok-yes" if t["ok"] else "ok-no"}">{"within" if t["ok"] else "outside"} {lo:.1%}–{hi:.1%}</td></tr>'
        for t in fa["false_alarm"])
    fam_ok = fa["family_ok"]
    out = [f'<p class="sub">On {fa["fair_histories"]:,} simulated fair histories of {fa["n_draws"]:,} draws '
           f'({"full run" if cal.get("latest", {}).get("full") else "latest quick check"}, '
           f'{e(_when(cal.get("latest", {}).get("at", cal["measured_at"])))}). A correct 5% test flags about 5%, not none.</p>',
           '<div class="table-scroll"><table><thead><tr><th>Test</th><th class="num">Flagged at p&lt;0.05</th>'
           '<th>Target 5%</th></tr></thead><tbody>' + rows + '</tbody></table></div>',
           f'<p class="muted">Whole verdict (adjusted, any test): {fa["family_false_alarm"]:.1%} of fair histories, '
           f'limit {core.ALPHA / 2:.1%} '
           f'<span class="{"ok-yes" if fam_ok else "ok-no"}">({"ok" if fam_ok else "too high"})</span>.</p>']
    if "flaws" in g:
        ids = [t["id"] for t in g["false_alarm"]]
        head = "".join(f'<th class="num">{label(i)}</th>' for i in ids)
        body = ""
        for flaw, f in g["flaws"].items():
            cells = "".join(f'<td class="num">{_level(game, flaw, f["detectable"][i])}</td>' for i in ids)
            body += (f'<tr><td>{e(f["what"])}</td>{cells}<td class="num"><b>{_level(game, flaw, f["detectable_family"])}</b></td></tr>')
        out.append(f'<h3>Smallest planted flaw caught {cal["power"]:.0%} of the time</h3>'
                   f'<p class="sub">Measured {e(_when(cal["measured_at"]))} at {g["n_draws"]:,} draws, '
                   f'{cal["settings"]["flawed"]} histories per size, using the verdict\'s adjusted p &lt; 0.05. '
                   f'Smaller flaws than these would probably go unnoticed.</p>'
                   f'<div class="table-scroll"><table><thead><tr><th>Flaw</th>{head}<th class="num">Verdict</th></tr></thead>'
                   f'<tbody>{body}</tbody></table></div>')
    return "\n".join(out)


def verdict_page(vres: dict, cal: dict | None, names: dict[str, dict[str, str]]) -> str:
    parts = [_head("Verdict history", 'Every verdict this site has recorded, the tests behind it and how reliable they are. '
                   'Only these tests count; everything else on the site is exploratory. <a href="methods.html">How the verdict is decided</a>'),
             '<section class="grid" aria-label="Verdict">']
    for g, r in vres["current"].items():
        parts.append(f'<div class="card c12" id="{g}-tests"><div class="card-head"><h2>{LABEL[g]}: the tests that count</h2>{_state(r["state"])}</div>'
                     f'<p class="sub">All {r["draws"]["n"]:,} draws from {core.fmt_date(r["draws"]["first_date"])} to '
                     f'{core.fmt_date(r["draws"]["last_date"])}. Adjusted p = Holm-adjusted within {LABEL[g]}, doubled because each '
                     f'game has half the 5% false-alarm budget. A result is unusual when adjusted p &lt; 0.05.</p>'
                     f'{_tests_table(r)}</div>')
    for g in core.GAMES:
        parts.append(f'<div class="card c6" id="{g}-history"><h2>{LABEL[g]}: past verdicts</h2>'
                     f'<p class="sub">One record per change of data, verdict or method, never overwritten. '
                     f'A correction is added beside the record it fixes.</p>{_timeline(g, vres)}</div>')
    for g in core.GAMES:
        parts.append(f'<div class="card c6" id="{g}-reliability"><h2>{LABEL[g]}: how reliable are the tests?</h2>'
                     f'{_calibration(g, cal, names[g])}</div>')
    parts.append('</section>')
    return "\n".join(parts)


# ---------------------------------------------------------------- methods page
def methods_page(vres: dict, cal: dict | None, names: dict[str, dict[str, str]]) -> str:
    cur = vres["current"]
    tests = "".join(f'<li><b>{LABEL[g]}:</b> ' + "; ".join(e(names[g].get(t, t)) for t in core.VERDICT_TESTS[g]) + "</li>"
                    for g in core.GAMES)
    changes = "".join(f'<tr><td>{e(c["date"])}</td><td class="num">{c["version"]}</td><td>{e(c["text"])}</td></tr>'
                      for c in core.METHOD_CHANGES)
    det = ""
    if cal and "flaws" in cal.get("games", {}).get("toto", {}):
        heavy = cal["games"]["toto"]["flaws"]["heavy"]["detectable_family"]
        digit = cal["games"]["fourd"]["flaws"]["digit"]["detectable_family"]
        det = (f' At the current history length the verdict would probably catch one TOTO ball drawn '
               f'{_level("toto", "heavy", heavy)} as often as each other ball, and one 4D first-position digit '
               f'{_level("fourd", "digit", digit)} as likely as each other digit, but not much smaller biases. See '
               f'<a href="verdict.html#toto-reliability">how reliable the tests are</a>.')
    rules = "".join(f"<li><code>{r}</code>: {e(t)}</li>" for r, t in (
        ("range", "TOTO numbers are 1–49; 4D winning numbers are exactly 4 digits"),
        ("repeats", "a TOTO draw has 6 different numbers and an additional number that is not one of them"),
        ("count", "a 4D draw has 1 first, 1 second, 1 third, 10 starter and 10 consolation numbers"),
        ("duplicates", "no draw date appears twice"),
        ("order", "draw dates increase with the draw number"),
        ("gaps", "every official draw number in the covered range is present once"),
        ("age", f"the latest draw is no more than {core.MAX_AGE_DAYS} days old")))
    files = "".join(f'<li><a href="{feeds.FOLDER}/{name}">{name}</a>: {e(text)}</li>' for name, text in feeds.FILES.items())
    lead = ("How the verdict is reached and what it cannot tell you. When the method changes, the change is dated at the bottom, "
            "and every past verdict keeps the method version it was made with.")
    return f"""{_head("Methods and limits", lead)}
<section class="card" aria-label="Methods and limits"><div class="prose">

<h3>What the verdict says</h3>
<p>Each game gets one verdict, made by fixed rules: <i>No evidence of bias</i>, <i>Unusual result, waiting to repeat</i>,
<i>Evidence of bias</i>, or <i>Not updated: data check failed</i>. The site never says the draws are proven fair. A
fair-looking history only rules out biases large enough for the tests to see.{det}</p>

<h3>Data source and checks</h3>
<p>Results are read from the public Singapore Pools result pages (<code>services/core/sgpools/scraper.py</code>) into SQLite. The
parsers are tested against saved real pages (<code>services/core/tests/</code>), including an old layout, a special draw and a broken
page, and the tests run in the daily job before anything is published. Before the verdict is computed, these data
checks run on every draw (<code>services/core/analysis/datacheck.py</code>); if any fails, that game's verdict is marked <i>Not
updated</i> and the job sends an alert naming the rule and the draw:</p>
<ul>{rules}</ul>

<h3>Periods covered</h3>
<ul>
<li><b>TOTO:</b> every 6/49 draw, from draw {core.TOTO_49_FIRST_DRAW} (9 Oct 2014) to draw {cur['toto']['draws']['last_no']}
({core.fmt_date(cur['toto']['draws']['last_date'])}). Older 6/45 draws are left out: numbers 46–49 could not be drawn then.</li>
<li><b>4D:</b> every draw from draw 1419 (1 Jan 2000) to draw {cur['fourd']['draws']['last_no']}
({core.fmt_date(cur['fourd']['draws']['last_date'])}), all 23 winning numbers per draw.</li>
<li>The verdict always uses all draws. The EDA filter (current year, current month) is exploratory.</li>
</ul>

<h3>The tests that count</h3>
<p>A small fixed set, written into method version {core.METHOD_VERSION}; changing it means a new dated method version.
Each compares the real history with 10,000
simulated fair histories of the same length (or uses the exact distribution).</p>
<ul>{tests}</ul>

<h3>The flag rule</h3>
<ul>
<li>Many tests on two games will produce some low p-values by chance, so the p-values are adjusted together. Each game
gets half of a 5% false-alarm budget; within a game the p-values are Holm-adjusted. A test is <i>unusual</i> when its
adjusted p is below 0.05. On fair draws, any of the {sum(len(v) for v in core.VERDICT_TESTS.values())} tests is
flagged in at most about 5% of runs.</li>
<li>A flag becomes <i>evidence</i> only if the same test is still flagged after at least
{core.CONFIRM_NEW_DRAWS['toto']} new TOTO draws or {core.CONFIRM_NEW_DRAWS['fourd']} new 4D draws (about three
months). Two runs on nearly the same draws are not independent confirmation, so the repeat must come with new draws.</li>
<li>Everything else is exploratory: the other EDA tests, the filtered scopes, and the whole deep tests page (bit tests,
ML distinguisher, betting agents, generator forensics, Chinese calendar and stars). Those pages adjust their own
p-values (Benjamini–Hochberg across each page) but never change the verdict.</li>
<li>Each test's false-alarm rate on fair data and the smallest planted flaw it catches are measured with fixed seeds:
a quick false-alarm check every run, and the full planted-flaw run whenever the test code changes.</li>
<li>The monthly bars on the Fairness page re-run today's tests on past data, with {core.HISTORY_SIMS:,} simulated histories per month.
They show how close each test has come to the flag line. They are not past verdicts and never change one.</li>
</ul>

<h3>How picks are kept</h3>
<p>The <a href="picks.html">picks</a> are made before each draw, stored in the database and committed to the public repository
by the daily job, then scored after the draw. Picks never change the odds: see <a href="odds.html">odds and return</a>.</p>
<ul>
<li><b>Seal.</b> New picks are written into a fixed text with the time, and the SHA-256 of that text is recorded
(<code>data/pick_seals.jsonl</code>, only ever added to). From then on the program refuses to change them. If picks must be replaced before
sales close, a new seal names the old one and both stay on record. A seal made after {core.SALES_CLOSE:%H:%M} on the day of the
draw is marked late. Picks made before sealing began are marked unsealed.</li>
<li><b>Outside timestamp.</b> The hash is sent to the public <a href="https://opentimestamps.org">OpenTimestamps</a> servers, which put it into a Bitcoin
block. That usually takes a few hours, so a stamp is first <i>pending</i>, then <i>confirmed</i> if the block was made before sales closed, or
<i>late</i> if not. A block's own time can be off by an hour or two. The proof files are in <code>data/seals/</code> and any OpenTimestamps verifier can
check them without this site.</li>
<li><b>Check it yourself.</b> The <a href="luck.html">ledger</a> recomputes every seal in your browser, and <a href="{CODE}/scripts/verify_picks.py">verify_picks.py</a> does the same offline with
nothing but Python. The daily job runs that script too, and publishes nothing if a seal does not match.</li>
</ul>

<h3>Winner counts</h3>
<p>The <a href="deep.html#toto">deep tests page</a> compares the number of TOTO winners in each prize group with the number expected for the tickets
sold. Sales come from Groups 3 and 4, which share a fixed part of the prize pool, and the expected count allows for how popular the drawn
numbers are (<code>services/core/analysis/winners.py</code>). It looks at ticketing, not at the draw, so it has no part in the verdict. Singapore Pools does not
publish 4D winner counts.</p>

<h3 id="data-files">Data files</h3>
<p>The values on this site are also published as files at addresses that stay the same. Every JSON file has a <code>format</code> number, which goes
up if a field is removed or changes meaning, the time it was built (<code>built_at</code>) and the last draw behind it (<code>data_to</code>).
Check <code>data_to</code> before relying on a copy.</p>
<ul>{files}</ul>

<h3>Known gaps</h3>
<ul>
<li><b>No draw machine or ball set data.</b> Splitting results by machine and ball set is the best way to find one
faulty set, because pooled tests can hide it. The official result pages do not publish which machine or ball set was
used (checked 31 Dec 2026 on TOTO draw 4247 and 4D draw 5440), so this site cannot test for it.</li>
<li><b>Repeated 4D numbers.</b> With about 4,000 draws of 23 numbers, almost every 4D number has already won, so the
"numbers repeating across draws" test saturates and cannot see a draw copying numbers from the previous one.</li>
<li><b>Small biases.</b> See the detectable-bias table in the <a href="verdict.html#toto-reliability">verdict history</a>. Anything smaller
would probably not show.</li>
<li><b>Only published results.</b> Cancelled draws and anything not on the result pages are outside the data.</li>
</ul>

<h3>How to report an error</h3>
<p>Open an issue at <a href="{REPO}/issues">{REPO}/issues</a> with the draw number and what looks wrong. If a bug changes
an old result, the old verdict record stays and a dated correction is added beside it.</p>

<h3>Method changes</h3>
<div class="table-scroll"><table><thead><tr><th>Date</th><th class="num">Version</th><th>Change</th></tr></thead>
<tbody>{changes}</tbody></table></div>
</div></section>"""


# ---------------------------------------------------------------- odds page
def odds_page(o: dict) -> str:
    money = lambda x: "–" if x is None else f"${x:,.0f}"  # noqa: E731
    rows = "".join(
        f'<tr><td>Group {g["group"]}</td><td>{g["need"]}</td><td class="num">1 in {g["odds"]:,.0f}</td>'
        f'<td class="num">{money(g["median"])}{"" if g["fixed"] else " <span class=muted>(shared)</span>"}</td>'
        f'<td class="num">{money(g["mean"])}</td><td class="num">{g["return"] * 100:.1f}¢</td></tr>' for g in o["groups"])
    tr = o["toto_return"]
    toto = (f'<p class="sub">A $1 TOTO ordinary bet is one set of 6 numbers. Groups 1–4 share a prize pool among the '
            f'winners, so the amount depends on how many people win; groups 5–7 pay fixed amounts. Return per $1 = '
            f'chance × average prize, from the {o["draws"]:,} 6/49 draws in the data. When nobody wins Group 1, its whole '
            f'prize is what a sole winner would have got; when nobody wins Group 2, the typical Group 2 share stands in.</p>'
            '<div class="table-scroll"><table><thead><tr><th>Prize</th><th>You need</th><th class="num">Odds</th>'
            '<th class="num">Typical prize</th><th class="num">Average prize</th><th class="num">Return per $1</th></tr></thead>'
            f'<tbody>{rows}</tbody><tfoot><tr><td colspan="2"><b>Any prize</b></td>'
            f'<td class="num">1 in {core.TOTO_ODDS / o["toto_any"]:,.1f}</td><td></td><td></td>'
            f'<td class="num"><b>{tr * 100:.1f}¢</b></td></tr></tfoot></table></div>'
            f'<p class="sub" style="margin-top:12px">On average a $1 TOTO set has paid back <b>{tr * 100:.0f}¢</b>, an average loss of '
            f'<b>{(1 - tr) * 100:.0f}¢ per $1</b>. Draw by draw the expected return ranged from '
            f'{o["toto_return_range"][0] * 100:.0f}¢ to {o["toto_return_range"][1] * 100:.0f}¢ (median '
            f'{o["toto_return_median"] * 100:.0f}¢). Large snowballed Group 1 prizes raise it: in {o["toto_above_1"]:,} of '
            f'{o["draws"]:,} draws the expected return was above $1, but even then a single set almost always wins '
            f'nothing, since 98% of sets win no prize at all. A Group 1 win is often shared; picking numbers other '
            f'players avoid can mean fewer people to share with, but never better odds.</p>')
    frows = "".join(
        f'<tr><td>{r["cat"].title()}</td><td class="num">{r["numbers"]}</td><td class="num">1 in {r["odds"]:,.0f}</td>'
        f'<td class="num">{money(r["big"])}</td><td class="num">{money(r["small"]) if r["small"] else "–"}</td></tr>'
        for r in o["fourd"])
    fourd = ('<p class="sub">A $1 4D bet is one 4-digit number. Every number has the same odds and fixed prizes. '
             'A Big bet wins on any of the 23 winning numbers; a Small bet only on the top three, for larger prizes.</p>'
             '<div class="table-scroll"><table><thead><tr><th>Prize</th><th class="num">Winning numbers</th>'
             '<th class="num">Odds</th><th class="num">Big bet pays</th><th class="num">Small bet pays</th></tr></thead>'
             f'<tbody>{frows}</tbody><tfoot><tr><td><b>Any prize</b></td><td class="num">23</td>'
             f'<td class="num">1 in {10000 / 23:,.0f} (Big) · 1 in {10000 / 3:,.0f} (Small)</td>'
             f'<td class="num"><b>{o["big_return"] * 100:.1f}¢</b></td><td class="num"><b>{o["small_return"] * 100:.1f}¢</b></td>'
             '</tr></tfoot></table></div>'
             f'<p class="sub" style="margin-top:12px">Return per $1: Big <b>{o["big_return"] * 100:.1f}¢</b> (an average loss of '
             f'{(1 - o["big_return"]) * 100:.1f}¢), Small <b>{o["small_return"] * 100:.1f}¢</b> (a loss of '
             f'{(1 - o["small_return"]) * 100:.1f}¢). This is exact: 4D prizes are fixed, so it does not depend on '
             'the history.</p>')
    cents = lambda x: f"{x * 100:.1f}¢"  # noqa: E731
    kpis = "".join(f'<div><span class="l">{l}</span><span class="v">{cents(v)}</span><span class="n">{n}</span></div>' for l, v, n in (
        ("TOTO, ordinary bet", tr, f'average over {o["draws"]:,} draws'), ("4D, Big bet", o["big_return"], "exact, fixed prizes"),
        ("4D, Small bet", o["small_return"], "exact, fixed prizes")))
    return (f'{_head("What $1 pays back", "The average return on a $1 bet, prize by prize. Every bet loses money on average, and no way of picking changes the odds.")}'
            f'<section class="kpis" aria-label="Average return per $1">{kpis}</section>'
            f'<section class="grid" style="margin-top:16px" aria-label="Odds and return"><div class="card c12" id="toto"><h2>TOTO odds and return</h2>{toto}</div>'
            f'<div class="card c12" id="4d"><h2>4D odds and return</h2>{fourd}'
            '<p class="muted">This is the context for the running totals in the '
            '<a href="luck.html">picks ledger</a>: every method is expected to lose at these rates, whatever it picks.</p>'
            '</div></section>')


# ---------------------------------------------------------------- build
def build(res: dict, out_dir) -> list:
    """res: the results of core.fairness()."""
    vres, cal, names, picks_data = res["verdict"], res["calibration"], res["names"], res["picks"]
    nav_data = shell.payload({"picks": {g: {"next": (picks_data.get(g) or {}).get("next")} for g in core.GAMES}})
    pages = {"home": home_page(vres, cal, res["history"], picks_data), "verdict": verdict_page(vres, cal, names),
             "methods": methods_page(vres, cal, names), "odds": odds_page(res["odds"])}
    return [shell.write(page, shell.render(shell.static("static_template.html"), page, nav_data, HOME_JS if page == "home" else "",
                                           extra={"__CONTENT__": content}), out_dir) for page, content in pages.items()]


# Pointing at a month's bar writes it out above the tables; the same figures are in the tables below the bars.
HOME_JS = """(function () {
  const out = document.getElementById("readout"), first = out.textContent;
  document.querySelectorAll(".strip").forEach((s) => {
    s.addEventListener("pointerover", (e) => { const b = e.target.closest("[data-t]"); if (b) out.textContent = b.dataset.t; });
    s.addEventListener("pointerleave", () => { out.textContent = first; });
  });
})();"""
