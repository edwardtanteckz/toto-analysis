"""The fairness pages: the dated verdict banner on the front page, and three server-rendered pages.

  verdict.html  the verdict per game, the tests behind it, the history of past verdicts and how reliable
                each test is (false-alarm rate and the smallest bias it would probably catch)
  methods.html  methods and limits: data, periods, the tests that count, the flag rule, how picks are kept,
                known gaps, how to report an error, and the dated method changes
  odds.html     odds by prize group and the average return per $1 ticket

Built by eda_report.build() in the same run as the other analyzer pages, so they always agree.
"""
from __future__ import annotations

import html
import json
from math import comb
from statistics import median

import report_pages
from analysis import calibration, datacheck, picks, stats, verdict
from analysis.verdict import LABEL, STATES

REPO = "https://github.com/edwardtanteckz/toto-analysis"
e = html.escape


def _p(x) -> str:
    if x is None:
        return "–"
    return "<0.0001" if x < 1e-4 else f"{x:.4f}" if x < 0.01 else f"{x:.3f}"


def _stat(x) -> str:
    return "–" if x is None else f"{x:.3f}" if abs(x) < 10 else f"{x:,.1f}"


def _state(s: str) -> str:
    return f'<span class="state {s}">{e(STATES[s])}</span>'


def _when(iso: str) -> str:
    return iso[:16].replace("T", " ")


# ---------------------------------------------------------------- front page banner
def banner(vres: dict) -> str:
    lines = "".join(
        f'<div class="vline">{_state(r["state"])}<span>{e(r["sentence"])} '
        f'<a href="verdict.html#{g}-tests">See the tests</a></span></div>'
        for g, r in vres["current"].items())
    checked = max(r["recorded_at"] for r in vres["current"].values())
    return (f'  <section class="grid" aria-label="Fairness verdict"><div class="card c12" id="verdict">\n'
            f'    <h2>Are the draws fair?</h2>\n    {lines}\n'
            f'    <p class="muted">Verdict recorded {e(_when(checked))} SGT. It comes from fixed rules: '
            f'<a href="methods.html">methods and limits</a>. No evidence of bias is not proof of fairness: '
            f'small biases need very long histories to show.</p>\n  </div></section>\n')


# ---------------------------------------------------------------- verdict page
def _tests_table(rec: dict) -> str:
    if not rec["tests"]:
        return f'<p class="muted">No tests this run: {e(rec["check"])}</p>'
    rows = "".join(
        f'<tr><td>{e(t["name"])}<div class="muted">{e(t["question"])}</div></td><td class="num">{_stat(t["stat"])}</td>'
        f'<td class="num">{_p(t["p"])}</td><td class="num">{_p(t["p_adj"])}</td>'
        f'<td><span class="verdict {"flag" if t["flagged"] else "ok"}">{"⚠ Unusual" if t["flagged"] else "✓ Not unusual"}</span></td></tr>'
        for t in rec["tests"])
    return ('<div class="table-scroll"><table><thead><tr><th>Test</th><th class="num">Statistic</th><th class="num">p</th>'
            '<th class="num">Adjusted p</th><th>Result</th></tr></thead><tbody>' + rows + '</tbody></table></div>')


def _timeline(game: str, vres: dict) -> str:
    recs = [r for r in vres["history"] if r["game"] == game][::-1]
    items = []
    for r in recs:
        fixes = "".join(f'<div class="fix"><b>Correction {e(_when(c["recorded_at"]))}:</b> {e(c["reason"])}</div>'
                        for c in vres["corrections"].get(r["id"], []))
        why = f'<div class="why">Changed: {e(r["change"])}</div>' if r.get("change") else ""
        changed = r.get("change") and not r["change"].startswith("First")
        items.append(
            f'<li class="{"changed" if changed else ""}"><span class="when">{e(_when(r["recorded_at"]))}</span> '
            f'{_state(r["state"])} draws {r["draws"]["first_no"]}–{r["draws"]["last_no"]} '
            f'({r["draws"]["n"]:,}, to {verdict.fmt_date(r["draws"]["last_date"])})<div>{e(r["sentence"])}</div>{why}'
            f'<div class="muted">method v{r["method_version"]} · code <code>{e(r["code_version"])}</code> · '
            f'data <code>{e(r["data_hash"])}</code> · id <code>{e(r["id"])}</code></div>{fixes}</li>')
    return f'<ol class="timeline">{"".join(items)}</ol>' if items else '<p class="muted">No verdicts recorded yet.</p>'


def _level(game: str, flaw: str, lv) -> str:
    """A flaw size as readers see it: heavy ball / favoured digit as a multiple, the others as a probability."""
    mult = flaw in ("heavy", "digit")
    if lv is None:
        top = calibration.LEVELS[game][flaw][-1]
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
           f'limit {verdict.ALPHA / 2:.1%} '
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
    parts = ['<section class="grid" aria-label="Verdict"><div class="card c12"><h2>The verdict</h2>']
    for g, r in vres["current"].items():
        parts.append(f'<div class="vline">{_state(r["state"])}<span>{e(r["sentence"])}</span></div>')
    parts.append('<p class="muted">Only the tests below count. Everything else on this site is exploratory. '
                 '<a href="methods.html">How the verdict is decided</a>.</p></div>')
    for g, r in vres["current"].items():
        parts.append(f'<div class="card c12" id="{g}-tests"><h2>{LABEL[g]}: the tests that count</h2>'
                     f'<p class="sub">All {r["draws"]["n"]:,} draws from {verdict.fmt_date(r["draws"]["first_date"])} to '
                     f'{verdict.fmt_date(r["draws"]["last_date"])}. Adjusted p = Holm-adjusted within {LABEL[g]}, doubled because each '
                     f'game has half the 5% false-alarm budget. A result is unusual when adjusted p &lt; 0.05.</p>'
                     f'{_tests_table(r)}</div>')
    for g in verdict.GAMES:
        parts.append(f'<div class="card c6" id="{g}-history"><h2>{LABEL[g]}: past verdicts</h2>'
                     f'<p class="sub">One record per change of data, verdict or method, never overwritten. '
                     f'A correction is added beside the record it fixes.</p>{_timeline(g, vres)}</div>')
    for g in verdict.GAMES:
        parts.append(f'<div class="card c6" id="{g}-reliability"><h2>{LABEL[g]}: how reliable are the tests?</h2>'
                     f'{_calibration(g, cal, names[g])}</div>')
    parts.append('</section>')
    return "\n".join(parts)


# ---------------------------------------------------------------- methods page
def methods_page(vres: dict, cal: dict | None, names: dict[str, dict[str, str]]) -> str:
    cur = vres["current"]
    tests = "".join(f'<li><b>{LABEL[g]}:</b> ' + "; ".join(e(names[g].get(t, t)) for t in verdict.VERDICT_TESTS[g]) + "</li>"
                    for g in verdict.GAMES)
    changes = "".join(f'<tr><td>{e(c["date"])}</td><td class="num">{c["version"]}</td><td>{e(c["text"])}</td></tr>'
                      for c in verdict.METHOD_CHANGES)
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
        ("age", f"the latest draw is no more than {datacheck.MAX_AGE_DAYS} days old")))
    return f"""<section class="grid" aria-label="Methods and limits"><div class="card c12 prose">
<h2>Methods and limits</h2>
<p>This page explains how the verdict on the front page is reached and what it cannot tell you. It is dated: when
the method changes, the change is listed at the bottom with its date, and every past verdict keeps the method version it
was made with, so a new rule cannot quietly change an old verdict.</p>

<h3>What the verdict says</h3>
<p>Each game gets one sentence, made by fixed rules: <i>No evidence of bias</i>, <i>Unusual result, waiting to repeat</i>,
<i>Evidence of bias</i>, or <i>Not updated: data check failed</i>. The site never says the draws are proven fair. A
fair-looking history only rules out biases large enough for the tests to see.{det}</p>

<h3>Data source and checks</h3>
<p>Results are read from the public Singapore Pools result pages (<code>sgpools/scraper.py</code>) into SQLite. The
parsers are tested against saved real pages (<code>tests/</code>), including an old layout, a special draw and a broken
page, and the tests run in the daily job before anything is published. Before the verdict is computed, these data
checks run on every draw (<code>analysis/datacheck.py</code>); if any fails, that game's verdict is marked <i>Not
updated</i> and the job sends an alert naming the rule and the draw:</p>
<ul>{rules}</ul>

<h3>Periods covered</h3>
<ul>
<li><b>TOTO:</b> every 6/49 draw, from draw {stats.TOTO_49_FIRST_DRAW} (9 Oct 2014) to draw {cur['toto']['draws']['last_no']}
({verdict.fmt_date(cur['toto']['draws']['last_date'])}). Older 6/45 draws are left out: numbers 46–49 could not be drawn then.</li>
<li><b>4D:</b> every draw from draw 1419 (1 Jan 2000) to draw {cur['fourd']['draws']['last_no']}
({verdict.fmt_date(cur['fourd']['draws']['last_date'])}), all 23 winning numbers per draw.</li>
<li>The verdict always uses all draws. The EDA filter (current year, current month) is exploratory.</li>
</ul>

<h3>The tests that count</h3>
<p>A small fixed set, written into method version {verdict.METHOD_VERSION}; changing it means a new dated method version.
Each compares the real history with 10,000
simulated fair histories of the same length (or uses the exact distribution).</p>
<ul>{tests}</ul>

<h3>The flag rule</h3>
<ul>
<li>Many tests on two games will produce some low p-values by chance, so the p-values are adjusted together. Each game
gets half of a 5% false-alarm budget; within a game the p-values are Holm-adjusted. A test is <i>unusual</i> when its
adjusted p is below 0.05. On fair draws, any of the {sum(len(v) for v in verdict.VERDICT_TESTS.values())} tests is
flagged in at most about 5% of runs.</li>
<li>A flag becomes <i>evidence</i> only if the same test is still flagged after at least
{verdict.CONFIRM_NEW_DRAWS['toto']} new TOTO draws or {verdict.CONFIRM_NEW_DRAWS['fourd']} new 4D draws (about three
months). Two runs on nearly the same draws are not independent confirmation, so the repeat must come with new draws.</li>
<li>Everything else is exploratory: the other EDA tests, the filtered scopes, and the whole deep tests page (bit tests,
ML distinguisher, betting agents, generator forensics, Chinese calendar and stars). Those pages adjust their own
p-values (Benjamini–Hochberg across each page) but never change the verdict.</li>
<li>Each test's false-alarm rate on fair data and the smallest planted flaw it catches are measured with fixed seeds:
a quick false-alarm check every run, and the full planted-flaw run whenever the test code changes.</li>
</ul>

<h3>How picks are kept</h3>
<p>The picks on the front page are made before each draw, stored in the database and committed to the public repository
by the daily job, then scored after the draw. The git history gives each commit a date, but the picks are not yet sealed
with a hash or stamped by an outside time service, so the record relies on the repository's history. Picks never
change the odds: see <a href="odds.html">odds and return</a>.</p>

<h3>Known gaps</h3>
<ul>
<li><b>No draw machine or ball set data.</b> Splitting results by machine and ball set is the best way to find one
faulty set, because pooled tests can hide it. The official result pages do not publish which machine or ball set was
used (checked 31 Dec 2026 on TOTO draw 4247 and 4D draw 5440), so this site cannot test for it.</li>
<li><b>Repeated 4D numbers.</b> With about 4,000 draws of 23 numbers, almost every 4D number has already won, so the
"numbers repeating across draws" test saturates and cannot see a draw copying numbers from the previous one.</li>
<li><b>Small biases.</b> See the detectable-bias table on the <a href="verdict.html">verdict page</a>. Anything smaller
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
TOTO_NEED = {1: "6 numbers", 2: "5 numbers + additional", 3: "5 numbers", 4: "4 numbers + additional",
             5: "4 numbers", 6: "3 numbers + additional", 7: "3 numbers"}
# 4D prize per $1 bet (Singapore Pools fixed prizes). Small bets pay on the top 3 prizes only.
FOURD_SMALL = {"first": 3000, "second": 2000, "third": 800}
FOURD_NUMS = {"first": 1, "second": 1, "third": 1, "starter": 10, "consolation": 10}


def toto_group_combos() -> dict[int, int]:
    """Winning combinations of 6 from 49 for each prize group (the additional number is one of the other 43)."""
    out = {}
    for (m, add), g in picks.TOTO_GROUPS.items():
        if g == 1:
            out[1] = 1
            continue
        # m main numbers matched; of the 6-m others, `add` of them is the additional number
        out[g] = comb(6, m) * (comb(1, 1) * comb(42, 6 - m - 1) if add else comb(42, 6 - m))
    return out


def odds_data(conn) -> dict:
    """TOTO odds per group and the average return of a $1 set. Groups 1 and 2 have no prize amount when
    nobody wins them: for Group 1 the whole prize (the draw's Group 1 amount) is what a sole winner would
    have got, so that is used; for Group 2 the median paid share stands in."""
    combos = toto_group_combos()
    shares: dict[int, list[int]] = {g: [] for g in combos}
    per_draw: dict[int, dict[int, int | None]] = {}
    for r in conn.execute("SELECT draw_no, prize_group, share_amount FROM toto_prizes WHERE draw_no >= ?",
                          (stats.TOTO_49_FIRST_DRAW,)):
        per_draw.setdefault(r["draw_no"], {})[r["prize_group"]] = r["share_amount"]
        if r["share_amount"] is not None:
            shares[r["prize_group"]].append(r["share_amount"])
    pool = {r["draw_no"]: r["group1_prize"] for r in conn.execute(
        "SELECT draw_no, group1_prize FROM toto_draws WHERE draw_no >= ?", (stats.TOTO_49_FIRST_DRAW,))}
    g2_typical = median(shares[2]) if shares[2] else 0
    amounts: dict[int, list[float]] = {g: [] for g in combos}
    returns = []
    for d, p in per_draw.items():
        if len(p) != len(combos):
            continue
        amt = dict(p)
        if amt[1] is None:
            amt[1] = pool.get(d)
        if amt[2] is None:
            amt[2] = g2_typical
        if any(v is None for v in amt.values()):
            continue
        for g, v in amt.items():
            amounts[g].append(v)
        returns.append(sum(combos[g] / picks.TOTO_ODDS * v for g, v in amt.items()))
    returns.sort()
    full = returns
    groups = [{"group": g, "need": TOTO_NEED[g], "combos": combos[g], "odds": picks.TOTO_ODDS / combos[g],
               "median": median(shares[g]) if shares[g] else None,
               "mean": sum(amounts[g]) / len(amounts[g]) if amounts[g] else None,
               "fixed": len(set(shares[g])) == 1} for g in sorted(combos)]
    for gr in groups:
        gr["return"] = (gr["mean"] or 0) * gr["combos"] / picks.TOTO_ODDS
    fourd = []
    for cat, k in FOURD_NUMS.items():
        fourd.append({"cat": cat, "numbers": k, "odds": 10000 / k, "big": picks.FOURD_BIG[cat],
                      "small": FOURD_SMALL.get(cat, 0)})
    return {
        "groups": groups, "toto_any": sum(combos.values()), "draws": len(full),
        "toto_return": sum(returns) / len(returns) if returns else None,
        "toto_return_median": median(returns) if returns else None,
        "toto_return_range": [returns[0], returns[-1]] if returns else None,
        "toto_above_1": sum(r > 1 for r in returns),
        "fourd": fourd,
        "big_return": sum(r["big"] * r["numbers"] for r in fourd) / 10000,
        "small_return": sum(r["small"] * r["numbers"] for r in fourd) / 10000,
    }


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
            f'<td class="num">1 in {picks.TOTO_ODDS / o["toto_any"]:,.1f}</td><td></td><td></td>'
            f'<td class="num"><b>{tr * 100:.1f}¢</b></td></tr></tfoot></table></div>'
            f'<p class="prose">On average a $1 TOTO set has paid back <b>{tr * 100:.0f}¢</b>, an average loss of '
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
             f'<p class="prose">Return per $1: Big <b>{o["big_return"] * 100:.1f}¢</b> (an average loss of '
             f'{(1 - o["big_return"]) * 100:.1f}¢), Small <b>{o["small_return"] * 100:.1f}¢</b> (a loss of '
             f'{(1 - o["small_return"]) * 100:.1f}¢). This is exact: 4D prizes are fixed, so it does not depend on '
             'the history.</p>')
    return (f'<section class="grid" aria-label="Odds and return"><div class="card c12"><h2>TOTO odds and return</h2>{toto}</div>'
            f'<div class="card c12"><h2>4D odds and return</h2>{fourd}'
            '<p class="muted">This is the context for the running profit and loss on the '
            '<a href="luck.html">pick analysis</a> page: every lens is expected to lose at these rates, whatever it picks.</p>'
            '</div></section>')


# ---------------------------------------------------------------- build
def build(vres: dict, cal: dict | None, odds: dict, names: dict, picks_data: dict, out_dir) -> list:
    template = (report_pages.WEB / "static_template.html").read_text(encoding="utf-8")
    nav_data = json.dumps({"picks": {g: {"next": (picks_data.get(g) or {}).get("next")} for g in verdict.GAMES}},
                          separators=(",", ":")).replace("</", "<\\/")
    pages = {"verdict": verdict_page(vres, cal, names), "methods": methods_page(vres, cal, names), "odds": odds_page(odds)}
    outs = []
    for page, content in pages.items():
        html_ = report_pages.render(template, page, nav_data, "", extra={"__CONTENT__": content})
        outs.append(report_pages.write(page, html_, out_dir))
    return outs
