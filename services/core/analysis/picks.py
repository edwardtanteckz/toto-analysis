"""Pre-draw number picks: 5 TOTO sets and 6 4D numbers per draw, each from a labelled lens (the last is the RL agent).

Honest framing: draws are fair, so every TOTO set has the same 1 in 13,983,816 jackpot
chance, and every 4D number has the same odds and fixed payout. The only lever analysis has
is TOTO's shared prize pools: picking numbers other players avoid means fewer people to split
with if you do win. Picks are generated once per draw (seeded by game + date) and stored.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import date, datetime, time, timedelta
from math import comb

import numpy as np

from analysis import seals, stats
from sgpools import db

TOTO_ODDS = comb(49, 6)                       # 13,983,816
# P(any TOTO prize) = P(>= 3 main numbers matched)
P_TOTO_ANY = sum(comb(6, k) * comb(43, 6 - k) for k in range(3, 7)) / TOTO_ODDS
P_4D_ANY = 23 / 10_000                         # "Big" bet wins on any of 23 prize numbers
FOURD_DRAW_DAYS = {2, 5, 6}                    # Wed, Sat, Sun
DRAW_TIME = time(18, 30)

# Lenses no longer generated; their stored picks are removed. TOTO "Posterior mean" with a flat prior ranked
# numbers exactly like raw counts, so it always repeated "Most common".
RETIRED = {"toto": ("Posterior mean",)}
# Lenses recomputed on every run until their draw is sealed: the RL agent's pick follows the latest trained model.
REFRESH = ("RL agent",)

# Prior popularity (log-scale bump) from published lotto-player studies: birthdays and lucky numbers.
LUCKY = {8: 0.03, 18: 0.03, 28: 0.03, 38: 0.02, 48: 0.01, 7: 0.02, 9: 0.015, 3: 0.01, 6: 0.01, 13: -0.01}


def _prior() -> np.ndarray:
    p = np.zeros(49)
    p[:31] += 0.03          # 1-31: birthdays (days of month)
    p[:12] += 0.02          # 1-12: also months
    for n, v in LUCKY.items():
        p[n - 1] += v
    return p - p.mean()


# ---------------------------------------------------------------- popularity model
def popularity_model(conn: sqlite3.Connection, before: date | None = None) -> dict:
    """Estimate how popular each number is with players from Singapore Pools' winning-share counts.

    For each draw, shares won in Group 5 (4 numbers) + Group 7 (3 numbers) rise when the drawn
    numbers are popular. Ridge-regress log(shares) on which numbers were drawn, controlling for
    draw size via log(Group 1 prize pool). Falls back to the prior if it doesn't beat a
    sales-only model in 5-fold cross-validation.
    """
    rows = conn.execute("""
        SELECT d.n1,d.n2,d.n3,d.n4,d.n5,d.n6,d.group1_prize, p5.winning_shares, p7.winning_shares
        FROM toto_draws d
        JOIN toto_prizes p5 ON p5.draw_no=d.draw_no AND p5.prize_group=5
        JOIN toto_prizes p7 ON p7.draw_no=d.draw_no AND p7.prize_group=7
        WHERE p5.winning_shares IS NOT NULL AND p7.winning_shares IS NOT NULL AND d.draw_date < ?""",
        ((before or date.max).isoformat(),)).fetchall()
    prior = _prior()
    if len(rows) < 60:
        return {"coef": prior.tolist(), "source": "prior", "cv_gain": None, "n": len(rows)}
    X = np.zeros((len(rows), 49))
    for i, r in enumerate(rows):
        X[i, np.array(r[:6]) - 1] = 1
    sales = np.log(np.array([max(r[6] or 1, 1) for r in rows], float))
    y = np.log(np.array([r[7] + r[8] for r in rows], float))

    def ridge(F, t, lam):
        A = np.c_[np.ones(len(F)), F]
        pen = np.eye(A.shape[1]) * lam
        pen[0, 0] = pen[1, 1] = 0                 # don't shrink intercept or sales term
        return np.linalg.solve(A.T @ A + pen, A.T @ t)

    F = np.c_[sales, X]
    folds = np.array_split(np.random.default_rng(0).permutation(len(y)), 5)
    best = (None, -np.inf)
    for lam in (3, 10, 30, 100):
        e_full = e_base = 0.0
        for f in folds:
            tr = np.setdiff1d(np.arange(len(y)), f)
            b = ridge(F[tr], y[tr], lam)
            e_full += ((np.c_[np.ones(len(f)), F[f]] @ b - y[f]) ** 2).sum()
            bb = np.linalg.lstsq(np.c_[np.ones(len(tr)), sales[tr]], y[tr], rcond=None)[0]
            e_base += ((np.c_[np.ones(len(f)), sales[f]] @ bb - y[f]) ** 2).sum()
        gain = 1 - e_full / e_base
        if gain > best[1]:
            best = (lam, gain)
    lam, gain = best
    if gain <= 0:
        return {"coef": prior.tolist(), "source": "prior", "cv_gain": float(gain), "n": len(rows)}
    coef = ridge(F, y, lam)[2:]
    coef = coef - coef.mean()
    blended = 0.7 * coef + 0.3 * prior
    return {"coef": blended.tolist(), "data_coef": coef.tolist(), "source": "data+prior",
            "cv_gain": float(gain), "lambda": lam, "n": len(rows)}


# ---------------------------------------------------------------- helpers
def _rng(game: str, draw_date: date, salt: int) -> np.random.Generator:
    h = hashlib.sha256(f"{game}|{draw_date.isoformat()}|{salt}".encode()).digest()
    return np.random.default_rng(int.from_bytes(h[:8], "big"))


def _max_run(nums) -> int:
    s = sorted(nums)
    best = run = 1
    for a, b in zip(s, s[1:]):
        run = run + 1 if b == a + 1 else 1
        best = max(best, run)
    return best


def _pattern_penalty(nums, last_draw: set[int]) -> float:
    s = sorted(nums)
    pen = 0.0
    if _max_run(s) >= 3:
        pen += 0.15
    diffs = {b - a for a, b in zip(s, s[1:])}
    if len(diffs) == 1:
        pen += 0.3                                  # arithmetic sequence
    if len({(n - 1) // 10 for n in s}) == 1:
        pen += 0.1                                  # all in one decade
    if any(all(n % k == 0 for n in s) for k in range(2, 8)):
        pen += 0.2                                  # all multiples of k
    if max(s) <= 31:
        pen += 0.1                                  # an all-birthday ticket
    pen += 0.05 * len(set(s) & last_draw)
    return pen


def _pattern_penalties(combos: np.ndarray, last_draw: set[int]) -> np.ndarray:
    """Vectorised _pattern_penalty for sorted combos (M,6)."""
    d = np.diff(combos, axis=1)
    pen = np.zeros(len(combos))
    pen += 0.15 * ((d[:, :-1] == 1) & (d[:, 1:] == 1)).any(1)
    pen += 0.3 * (d == d[:, :1]).all(1)
    dec = (combos - 1) // 10
    pen += 0.1 * (dec == dec[:, :1]).all(1)
    pen += 0.2 * np.any([(combos % k == 0).all(1) for k in range(2, 8)], axis=0)
    pen += 0.1 * (combos[:, -1] <= 31)
    if last_draw:
        pen += 0.05 * np.isin(combos, list(last_draw)).sum(1)
    return pen


_SUM_Q: tuple[float, float] | None = None


def _typical_sum_range() -> tuple[float, float]:
    global _SUM_Q
    if _SUM_Q is None:
        sim = np.sort(np.argpartition(np.random.default_rng(1).random((100_000, 49)), 6, axis=1)[:, :6] + 1, axis=1).sum(1)
        lo, hi = np.quantile(sim, [0.25, 0.75])
        _SUM_Q = (float(lo), float(hi))
    return _SUM_Q


def _overlap_ok(cand, chosen, max_overlap=2) -> bool:
    return all(len(set(cand) & set(c)) <= max_overlap for c in chosen)


# ---------------------------------------------------------------- TOTO lenses
def _toto_sets(conn, draw_date: date, salt: int) -> list[dict]:
    rng = _rng("toto", draw_date, salt)
    draws = [d for d in stats.load_toto(conn) if d["draw_date"] < draw_date.isoformat()]  # only what was known before
    last = {draws[-1][f"n{i}"] for i in range(1, 7)} if draws else set()
    counts = np.zeros(49)
    for d in draws:
        for i in range(1, 7):
            counts[d[f"n{i}"] - 1] += 1
    pop = popularity_model(conn, before=draw_date)
    coef = np.array(pop["coef"])
    chosen: list[list[int]] = []

    # 1) anti-popular: sample 50k combos, pick randomly among the least popular 1%
    keys = rng.random((50_000, 49))
    combos = np.sort(np.argpartition(keys, 6, axis=1)[:, :6] + 1, axis=1)
    score = coef[combos - 1].sum(1) + _pattern_penalties(combos, last)
    pool = combos[np.argsort(score)[:500]]
    anti = sorted(int(x) for x in pool[rng.integers(len(pool))])
    chosen.append(anti)
    src = "Singapore Pools winning-share data + birthday/lucky-number prior" if pop["source"] != "prior" else "birthday/lucky-number prior"

    # 2) typical profile: the most common shape of a fair draw
    lo, hi = _typical_sum_range()
    while True:
        c = sorted(int(x) for x in rng.choice(49, 6, replace=False) + 1)
        odd = sum(n % 2 for n in c)
        low = sum(n <= 24 for n in c)
        if (lo <= sum(c) <= hi and odd in (2, 3, 4) and 2 <= low <= 4 and _max_run(c) < 3
                and len({(n - 1) // 10 for n in c}) >= 4 and _overlap_ok(c, chosen)):
            break
    chosen.append(c)

    # 3) Bayesian posterior draw
    while True:
        p = rng.dirichlet(1 + counts)
        c = sorted(int(x) for x in rng.choice(49, 6, replace=False, p=p) + 1)
        if _overlap_ok(c, chosen):
            break
    chosen.append(c)

    # 4) most common: the 6 numbers drawn most often so far (ties -> lower number)
    order = np.argsort(-counts, kind="stable")
    common = sorted(int(i) + 1 for i in order[:6])
    top_c = ", ".join(f"{n} ({int(counts[n - 1])}x)" for n in common)
    exp_c = counts.sum() / 49

    return [
        {"lens": "Anti-popular", "numbers": chosen[0],
         "rationale": f"Numbers other players tend to avoid (from {src}). Same odds, but fewer people to share a win with."},
        {"lens": "Typical profile", "numbers": chosen[1],
         "rationale": f"Sum {sum(chosen[1])} (middle 50% is {lo:.0f}–{hi:.0f}), {sum(n % 2 for n in chosen[1])} odd, spread across decades. "
                      "Common shapes are common only because most combinations look like this."},
        {"lens": "Bayesian posterior", "numbers": chosen[2],
         "rationale": "Drawn from the posterior over number probabilities given past draws. The posterior is almost uniform, so this is close to random."},
        {"lens": "Most common", "numbers": common,
         "rationale": f"The 6 numbers drawn most often in {len(draws):,} 6/49 draws: {top_c}; a fair machine averages {exp_c:.0f} each. "
                      "Past frequency doesn't change future odds."},
    ] + _rl_set(conn, "toto", draw_date)


# ---------------------------------------------------------------- 4D lenses
def _fourd_sets(conn, draw_date: date, salt: int) -> list[dict]:
    rng = _rng("4d", draw_date, salt)
    draws = [d for d in stats.load_fourd(conn) if d["draw_date"] < draw_date.isoformat()]
    digits = np.array([[int(ch) for ch in n] for d in draws for _, n in d["numbers"]]) if draws else np.zeros((0, 4), int)
    pos_counts = np.stack([np.bincount(digits[:, p], minlength=10) for p in range(4)]) if len(digits) else np.zeros((4, 10))
    out = ["".join(str(d) for d in rng.choice(10, 4, replace=False))]  # 1) all-different digits
    while True:  # 2) posterior per position
        n = "".join(str(int(rng.choice(10, p=rng.dirichlet(1 + pos_counts[p])))) for p in range(4))
        if n not in out:
            out.append(n)
            break
    while True:  # 3) uniform
        n = f"{int(rng.integers(10_000)):04d}"
        if n not in out:
            out.append(n)
            break
    # 4) most common: the whole number that has won most often (any of the 23 prizes); ties -> most recent
    freq: dict[str, list[int]] = {}
    for i, d in enumerate(draws):
        for _, num in d["numbers"]:
            f = freq.setdefault(num, [0, 0])
            f[0] += 1
            f[1] = i
    ranked = sorted(freq.items(), key=lambda kv: (-kv[1][0], -kv[1][1])) or [("0000", [0, 0])]
    common, (common_n, _) = next(((k, v) for k, v in ranked if k not in out), ranked[0])
    out.append(common)
    # 5) closest to the posterior mean: per position, the digit with the highest posterior mean
    #    (flat Dirichlet + counts). If taken, swap in the runner-up digit where the gap is smallest.
    post = (1 + pos_counts) / (10 + pos_counts.sum(1, keepdims=True))
    best = [int(np.argmax(post[p])) for p in range(4)]
    pm = "".join(map(str, best))
    if pm in out:
        gaps = []
        for p in range(4):
            second = int(np.argsort(-post[p], kind="stable")[1])
            gaps.append((post[p][best[p]] - post[p][second], p, second))
        _, p, second = min(gaps)
        best[p] = second
        pm = "".join(map(str, best))
    out.append(pm)
    n_nums = sum(len(d["numbers"]) for d in draws)
    return [
        {"lens": "Most common pattern", "numbers": out[0],
         "rationale": "All four digits different, the most common pattern (50.4% of numbers). Every number still has the same odds."},
        {"lens": "Bayesian digit posterior", "numbers": out[1],
         "rationale": "Each digit drawn from its position's posterior given past results. Posteriors are almost uniform."},
        {"lens": "Pure random", "numbers": out[2],
         "rationale": "Uniform 0000–9999. 4D pays fixed prizes, so no number is worth more than another."},
        {"lens": "Most common", "numbers": out[3],
         "rationale": f"The number that has won most often: {common_n} times among {n_nums:,} prize numbers in {len(draws):,} draws "
                      f"(a fair machine averages {n_nums / 10_000:.1f}). Past frequency doesn't change future odds."},
        {"lens": "Posterior mean", "numbers": out[4],
         "rationale": "Each position's digit with the highest posterior mean probability (flat Dirichlet prior + all draws): "
                      + ", ".join(f"pos {p + 1} '{out[4][p]}' {post[p][int(out[4][p])]:.4f}" for p in range(4))
                      + " vs 0.1000 if fair."},
    ] + _rl_set(conn, "fourd", draw_date)


def _rl_set(conn, game: str, draw_date: date) -> list[dict]:
    """The deep RL agent's most likely ticket (models/rl_<game>.npz, see rl/train.py). Empty if no model is exported."""
    try:
        from rl import infer
        got = infer.pick(conn, game, draw_date)
    except Exception:  # a missing or broken model must never stop the daily picks
        return []
    if got is None:
        return []
    m = got["meta"]
    perf = ""
    if m.get("test_return") is not None:
        perf = (f" On unseen 2025+ draws it returned {m['test_return'] * 100:+.0f}% per $1 vs "
                f"{m['test_random'] * 100:+.0f}% for a random ticket.")
    if game == "toto":
        p = got["probs"]
        top = f"its 6 most likely numbers (first-pick chance {min(p[n - 1] for n in got['numbers']) * 100:.1f}–{max(p[n - 1] for n in got['numbers']) * 100:.1f}% each vs 2.0% uniform)"
    else:
        p = got["probs"]
        top = "its most likely digit in each position (" + ", ".join(f"{p[i][int(d)] * 100:.0f}%" for i, d in enumerate(got["numbers"])) + " vs 10% uniform)"
    return [{"lens": "RL agent", "numbers": got["numbers"],
             "rationale": f"Deep reinforcement-learning agent (PPO + Population Based Training), {top}.{perf} "
                          "It can't predict a random draw; see the RL pages."}]

# ---------------------------------------------------------------- draw dates
def next_fourd_date(now: datetime | None = None) -> date:
    now = now or datetime.now()
    d = now.date()
    if d.weekday() in FOURD_DRAW_DAYS and now.time() < DRAW_TIME:
        return d
    d += timedelta(days=1)
    while d.weekday() not in FOURD_DRAW_DAYS:
        d += timedelta(days=1)
    return d


def next_toto_date(conn) -> date:
    from sgpools import scraper
    nxt = scraper.fetch_next_toto()
    db.record_next_toto(conn, nxt)
    return nxt.draw_date


# ---------------------------------------------------------------- persistence
def get_picks(conn, game: str, draw_date: date) -> list[dict]:
    rows = conn.execute("SELECT * FROM picks WHERE game=? AND draw_date=? ORDER BY set_no",
                        (game, draw_date.isoformat())).fetchall()
    return [dict(r, numbers=json.loads(r["numbers"])) for r in rows]


def ensure(conn, game: str, draw_date: date, regenerate: bool = False, supersede: str | None = None) -> bool:
    """Create picks for (game, draw_date) if missing. Returns True if new picks were written.

    The picks of a sealed draw never change, unless `supersede` gives a reason before sales close: the caller then
    seals the replacement, and the old picks stay in the seal file."""
    sealed = [d for g, d in seals.current(seals.load()) if g == game]
    retired = RETIRED.get(game, ())
    if retired:
        marks = lambda values: ",".join("?" * len(values))
        with conn:
            conn.execute(f"DELETE FROM picks WHERE game=? AND lens IN ({marks(retired)}) AND draw_date NOT IN ({marks(sealed)})",
                         (game, *retired, *sealed))
    existing = get_picks(conn, game, draw_date)
    if existing and draw_date.isoformat() in sealed:
        if not regenerate:
            return False
        check_may_replace(game, draw_date, supersede)
    gen = _toto_sets if game == "toto" else _fourd_sets
    if existing and not regenerate:
        # Picks made before a lens was added get the new lenses appended; the sets already
        # published stay as they are. Never touch a draw that has been scored.
        if any(r["result"] for r in existing):
            return False
        salt = existing[0]["salt"]
        sets = gen(conn, draw_date, salt)
        fresh = {s["lens"]: s for s in sets}
        # a refreshable lens is replaced only when its pick changed (new model), or dropped if it is gone
        stale = [r for r in existing if r["lens"] in REFRESH
                 and (r["lens"] not in fresh or r["numbers"] != fresh[r["lens"]]["numbers"])]
        if stale:
            with conn:
                conn.executemany("DELETE FROM picks WHERE game=? AND draw_date=? AND lens=?",
                                 [(game, draw_date.isoformat(), r["lens"]) for r in stale])
            existing = [r for r in existing if r not in stale]
        have = {r["lens"] for r in existing}
        new = [s for s in sets if s["lens"] not in have]
        if not new:
            return False
        with conn:
            conn.executemany(
                "INSERT INTO picks (game, draw_date, set_no, lens, numbers, rationale, salt, created_at) VALUES (?,?,?,?,?,?,?,?)",
                [(game, draw_date.isoformat(), max((r["set_no"] for r in existing), default=0) + i, s["lens"],
                  json.dumps(s["numbers"]), s["rationale"],
                  salt, db.now()) for i, s in enumerate(new, 1)])
        return True
    salt = (max(r["salt"] for r in existing) + 1) if existing else 0
    sets = gen(conn, draw_date, salt)
    with conn:
        conn.execute("DELETE FROM picks WHERE game=? AND draw_date=?", (game, draw_date.isoformat()))
        conn.executemany(
            "INSERT INTO picks (game, draw_date, set_no, lens, numbers, rationale, salt, created_at) VALUES (?,?,?,?,?,?,?,?)",
            [(game, draw_date.isoformat(), i, s["lens"], json.dumps(s["numbers"]), s["rationale"], salt, db.now())
             for i, s in enumerate(sets, 1)])
    return True


def check_may_replace(game: str, draw_date: date, supersede: str | None) -> None:
    """Raise SealedError when the picks of this draw are sealed and may not be replaced."""
    d = draw_date.isoformat()
    if not seals.is_sealed(game, d):
        return
    name = f"The {seals.NAMES[game]} picks for {d} are sealed"
    if not supersede:
        raise seals.SealedError(f'{name}. To replace them, use --supersede "reason": the old picks stay on record.')
    if seals.verdict.sg_now() >= seals.closes(d):
        raise seals.SealedError(f"{name} and sales have closed, so they can no longer be replaced.")


def ensure_next(conn, regenerate: bool = False, supersede: str | None = None,
                games: tuple[str, ...] = ("toto", "fourd")) -> tuple[dict[str, date], bool]:
    """Make sure the next TOTO and 4D draws have picks. Returns (dates, any_new_picks)."""
    dates = {g: next_toto_date(conn) if g == "toto" else next_fourd_date() for g in games}
    if regenerate:                      # check every draw first, so a refusal changes nothing
        for game, d in dates.items():
            check_may_replace(game, d, supersede)
    created = [ensure(conn, game, d, regenerate, supersede) for game, d in dates.items()]
    if supersede:
        for game, d in dates.items():
            seals.seal(conn, game, d, replace=supersede)
    return dates, any(created)


# ---------------------------------------------------------------- scoring
TOTO_GROUPS = {(6, False): 1, (6, True): 1, (5, True): 2, (5, False): 3, (4, True): 4,
               (4, False): 5, (3, True): 6, (3, False): 7}


def score_toto(nums: list[int], win: list[int], additional: int) -> tuple[int, bool, int | None]:
    m = len(set(nums) & set(win))
    add = additional in nums
    return m, add, TOTO_GROUPS.get((m, add))


def fourd_near_miss(pick: str, winners) -> tuple[int, str | None, str | None]:
    """Most digits in the right position against any winning number: (digits, number, category)."""
    best = (-1, None, None)
    for w, c in winners:
        m = sum(a == b for a, b in zip(pick, w))
        if m > best[0]:
            best = (m, w, c)
    return best


def score_past(conn) -> int:
    """Score stored picks whose draw has a result. Returns number of picks scored."""
    n = 0
    # unscored picks, picks marked "no draw" (its result page may have been unreadable until now), and 4D picks scored
    # before the near-miss fields were stored
    pending = conn.execute("SELECT * FROM picks WHERE result IS NULL OR result LIKE '%no_draw%' OR "
                           "(game='fourd' AND result NOT LIKE '%best_match%')").fetchall()
    latest = db.newest_dates(conn)
    with conn:
        for p in pending:
            nums = json.loads(p["numbers"])
            if p["game"] == "toto":
                d = conn.execute("SELECT * FROM toto_draws WHERE draw_date=?", (p["draw_date"],)).fetchone()
                if d is None:
                    if p["result"] is None and latest["toto"] and p["draw_date"] < latest["toto"]:
                        conn.execute("UPDATE picks SET result=? WHERE game=? AND draw_date=? AND set_no=?",
                                     (json.dumps({"no_draw": True}), p["game"], p["draw_date"], p["set_no"]))
                    continue
                win = [d[f"n{i}"] for i in range(1, 7)]
                m, add, group = score_toto(nums, win, d["additional"])
                amt = None
                if group:
                    r = conn.execute("SELECT share_amount FROM toto_prizes WHERE draw_no=? AND prize_group=?", (d["draw_no"], group)).fetchone()
                    amt = r[0] if r else None
                result = {"draw_no": d["draw_no"], "matched": m, "additional": add, "group": group, "amount": amt}
                prize = f"Group {group}" if group else None
            else:
                d = conn.execute("SELECT draw_no FROM fourd_draws WHERE draw_date=?", (p["draw_date"],)).fetchone()
                if d is None:
                    if p["result"] is None and latest["fourd"] and p["draw_date"] < latest["fourd"]:
                        conn.execute("UPDATE picks SET result=? WHERE game=? AND draw_date=? AND set_no=?",
                                     (json.dumps({"no_draw": True}), p["game"], p["draw_date"], p["set_no"]))
                    continue
                winners = conn.execute("SELECT number, category FROM fourd_numbers WHERE draw_no=? ORDER BY "
                                       "CASE category WHEN 'first' THEN 1 WHEN 'second' THEN 2 WHEN 'third' THEN 3 "
                                       "WHEN 'starter' THEN 4 ELSE 5 END, position", (d["draw_no"],)).fetchall()
                cat = next((c for n, c in winners if n == nums), None)
                best, closest, closest_cat = fourd_near_miss(nums, winners)
                result = {"draw_no": d["draw_no"], "category": cat, "amount": FOURD_BIG.get(cat, 0),
                          "best_match": best, "closest": closest, "closest_cat": closest_cat}
                prize = cat
            conn.execute("UPDATE picks SET result=?, prize=? WHERE game=? AND draw_date=? AND set_no=?",
                         (json.dumps(result), prize, p["game"], p["draw_date"], p["set_no"]))
            n += 1
    return n


# ---------------------------------------------------------------- report payload
# 4D "Big" bet payout per $1 (Singapore Pools fixed prizes)
FOURD_BIG = {"first": 2000, "second": 1000, "third": 490, "starter": 250, "consolation": 60}
TOTO_MATCH_PMF = [comb(6, k) * comb(43, 6 - k) / TOTO_ODDS for k in range(7)]
_POS_CDF = np.cumsum([comb(4, k) * 0.1 ** k * 0.9 ** (4 - k) for k in range(5)])
# best positional digit match of one pick against any of the 23 winning numbers: P(max <= k) = F(k)^23
FOURD_BEST_PMF = np.diff(np.r_[0.0, _POS_CDF ** 23]).tolist()


def _history(conn, game: str) -> list[dict]:
    """Every scored pick, grouped by draw, with the actual result alongside."""
    rows = conn.execute("SELECT * FROM picks WHERE game=? AND result IS NOT NULL ORDER BY draw_date, set_no", (game,)).fetchall()
    by_date: dict[str, dict] = {}
    for r in rows:
        res = json.loads(r["result"])
        if res.get("no_draw"):
            continue
        nums = json.loads(r["numbers"])
        h = by_date.get(r["draw_date"])
        if h is None:
            if game == "toto":
                d = conn.execute("SELECT * FROM toto_draws WHERE draw_no=?", (res["draw_no"],)).fetchone()
                h = {"date": r["draw_date"], "no": d["draw_no"],
                     "nums": [d[f"n{i}"] for i in range(1, 7)], "add": d["additional"], "sets": []}
            else:
                winners = [(w[0], w[1]) for w in conn.execute(
                    "SELECT number, category FROM fourd_numbers WHERE draw_no=?", (res["draw_no"],))]
                top = {c: n for n, c in winners if c in ("first", "second", "third")}
                h = {"date": r["draw_date"], "no": res["draw_no"], "first": top.get("first"), "second": top.get("second"),
                     "third": top.get("third"), "winners": winners, "sets": []}
            by_date[r["draw_date"]] = h
        if game == "toto":
            h["sets"].append({"lens": r["lens"], "numbers": nums, "matched": res["matched"], "add": res["additional"],
                              "group": res["group"], "amount": res["amount"] or 0})
        else:
            cat = res.get("category")
            # closest near-miss: most digits in the right position against any of the 23 winners
            best, best_n, best_c = fourd_near_miss(nums, h["winners"])
            h["sets"].append({"lens": r["lens"], "numbers": nums, "category": cat, "amount": FOURD_BIG.get(cat, 0),
                              "best_match": best, "closest": best_n, "closest_cat": best_c})
    for h in by_date.values():
        h.pop("winners", None)
    return list(by_date.values())


def latest_draws(conn) -> dict[str, dict]:
    """The newest result of each game, for the data files."""
    t = conn.execute("SELECT * FROM toto_draws ORDER BY draw_no DESC LIMIT 1").fetchone()
    f = conn.execute("SELECT * FROM fourd_draws ORDER BY draw_no DESC LIMIT 1").fetchone()
    by_cat: dict[str, list[str]] = {}
    for r in conn.execute("SELECT category, number FROM fourd_numbers WHERE draw_no=? ORDER BY category, position", (f["draw_no"],)):
        by_cat.setdefault(r["category"], []).append(r["number"])
    return {"toto": {"draw_no": t["draw_no"], "draw_date": t["draw_date"], "numbers": [t[f"n{i}"] for i in range(1, 7)],
                     "additional": t["additional"], "group1_prize": t["group1_prize"],
                     "prizes": [{"group": r["prize_group"], "share_amount": r["share_amount"], "winning_shares": r["winning_shares"] or 0}
                                for r in conn.execute("SELECT * FROM toto_prizes WHERE draw_no=? ORDER BY prize_group", (t["draw_no"],))]},
            "fourd": {"draw_no": f["draw_no"], "draw_date": f["draw_date"],
                      **{k: f[k] for k in ("first", "second", "third")},
                      **{k: by_cat.get(k, []) for k in ("starter", "consolation")}}}


def report_data(conn) -> dict:
    out = {}
    for game, p_any in (("toto", P_TOTO_ANY), ("fourd", P_4D_ANY)):
        live_dates = [r[0] for r in conn.execute(
            "SELECT DISTINCT draw_date FROM picks WHERE game=? ORDER BY draw_date", (game,))]
        pending = [d for d in live_dates if conn.execute(
            "SELECT 1 FROM picks WHERE game=? AND draw_date=? AND result IS NULL", (game, d)).fetchone()]
        scored = [d for d in live_dates if d not in pending]
        history = _history(conn, game)
        n_live = sum(len(h["sets"]) for h in history)
        g = {"next": None, "last": None, "history": history,
             "record": {"since": scored[0] if scored else None, "sets": n_live,
                        "prizes": sum(1 for h in history for s in h["sets"] if s["amount"]), "expected": n_live * p_any}}
        if pending:
            nxt = pending[-1]
            g["next"] = {"date": nxt, "sets": [{k: s[k] for k in ("lens", "numbers", "rationale")}
                                              for s in get_picks(conn, game, date.fromisoformat(nxt))]}
        if scored:
            last = scored[-1]
            sets = get_picks(conn, game, date.fromisoformat(last))
            res = json.loads(sets[0]["result"]) if sets else {}
            draw = None
            if game == "toto" and res.get("draw_no"):
                d = conn.execute("SELECT * FROM toto_draws WHERE draw_no=?", (res["draw_no"],)).fetchone()
                draw = {"no": d["draw_no"], "nums": [d[f"n{i}"] for i in range(1, 7)], "add": d["additional"],
                        "prizes": [{"group": r["prize_group"], "amount": r["share_amount"], "shares": r["winning_shares"]}
                                   for r in conn.execute("SELECT * FROM toto_prizes WHERE draw_no=? ORDER BY prize_group",
                                                         (res["draw_no"],))]}
            elif game == "fourd" and res.get("draw_no"):
                rows = conn.execute("SELECT category, number FROM fourd_numbers WHERE draw_no=? ORDER BY category, position",
                                    (res["draw_no"],)).fetchall()
                by_cat: dict[str, list[str]] = {}
                for r in rows:
                    by_cat.setdefault(r["category"], []).append(r["number"])
                draw = {"no": res["draw_no"], "winners": [r["number"] for r in rows], "by_cat": by_cat}
            g["last"] = {"date": last, "draw": draw,
                         "sets": [{"lens": s["lens"], "numbers": s["numbers"], "result": json.loads(s["result"]), "prize": s["prize"]} for s in sets]}
        out[game] = g
    out["popularity"] = popularity_model(conn)
    out["seals"] = seals.page_data()
    out["latest"] = latest_draws(conn)
    out["toto_odds"] = TOTO_ODDS
    out["p_toto_any"] = P_TOTO_ANY
    out["p_4d_any"] = P_4D_ANY
    out["toto_match_pmf"] = TOTO_MATCH_PMF
    out["fourd_best_pmf"] = FOURD_BEST_PMF
    out["fourd_big"] = FOURD_BIG
    return out
