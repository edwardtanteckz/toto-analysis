"""Chinese calendar and star features vs the drawn numbers.

Folk systems say some days favour some numbers. That is a testable claim: label every draw date with
its calendar features, then ask whether the numbers drawn differ between the groups by more than
chance allows.

Features (from the `lunar_python` library): lunar month, moon phase (from the lunar day), zodiac year,
the day's zodiac animal (earthly branch), the day's element (heavenly stem, Wu Xing), the 28 lunar
mansions, the 12 day officers (Jian Chu), the day's flying star (Nine Stars), auspicious vs
inauspicious day (Yellow / Black Path), and the Western zodiac sign. Weekday is included as a plain
control with no folk meaning.

For each feature:
  * chi-square of feature group x number drawn (TOTO: 49 numbers; 4D: digit in each position, all 23
    winning numbers), with a permutation null: shuffle the labels across draws and recompute. This
    respects the without-replacement structure and the sparse cells.
  * the same for a simple summary (TOTO: sum of the six numbers; 4D: the 1st prize), as an F statistic.
  * out-of-sample check: learn each group's "lucky numbers" on the first 70% of draws, then count how
    often they come up in the last 30%. In-sample they always look good. That is over-fitting.
All p-values are then corrected together (Benjamini-Hochberg), because testing 11 calendars x 2
outcomes will throw up a "significant" one by chance about two times in three.
"""
from __future__ import annotations

import numpy as np

from .common import SEED, TOTO_K, TOTO_N, digits_of, emp_p, finish, fourd_all, test, toto_indicator, toto_main

ANIMAL = dict(zip("鼠牛虎兔龙蛇马羊猴鸡狗猪", ["Rat", "Ox", "Tiger", "Rabbit", "Dragon", "Snake", "Horse", "Goat", "Monkey", "Rooster", "Dog", "Pig"]))
STEM_ELEMENT = dict(zip("甲乙丙丁戊己庚辛壬癸", ["Wood 木", "Wood 木", "Fire 火", "Fire 火", "Earth 土", "Earth 土", "Metal 金", "Metal 金", "Water 水", "Water 水"]))
SIGN = dict(zip(["白羊", "金牛", "双子", "巨蟹", "狮子", "处女", "天秤", "天蝎", "射手", "摩羯", "水瓶", "双鱼"],
                ["Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo", "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces"]))
LUCK = {"吉": "Auspicious 吉 (Yellow Path)", "凶": "Inauspicious 凶 (Black Path)"}
WEEKDAY = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
MIN_GROUP = 8            # groups with fewer draws are left out of that feature's test
TRAIN_FRAC = 0.7

FEATURES = [  # key, name, what it is
    ("lunar_month", "Lunar month", "month of the Chinese lunar calendar (leap months count with their month)"),
    ("moon", "Moon phase", "quarter of the lunar month: new (days 1-7), waxing (8-15), full to waning (16-22), dark (23-30)"),
    ("year_animal", "Zodiac year", "the year's animal, e.g. 2026 is a Horse year"),
    ("day_animal", "Day animal (earthly branch)", "the 12-day cycle of animals"),
    ("day_element", "Day element (Wu Xing)", "wood, fire, earth, metal or water, from the day's heavenly stem"),
    ("mansion", "Lunar mansion (28 宿)", "the star mansion that rules the day"),
    ("officer", "Day officer (建除十二值星)", "the 12 'duty stars' used to pick lucky days"),
    ("nine_star", "Flying star of the day (九星)", "the Nine Stars number for the day"),
    ("path", "Auspicious or inauspicious day", "Yellow Path (吉) vs Black Path (凶) days"),
    ("western", "Western zodiac sign", "the sun sign on the draw date"),
    ("weekday", "Weekday (plain control)", "no folk meaning: a baseline for comparison"),
]


def available() -> bool:
    try:
        import lunar_python  # noqa: F401
        return True
    except ImportError:
        return False


def labels_for(dates: list[str]) -> dict[str, list[str]]:
    from datetime import date

    from lunar_python import Solar
    out = {k: [] for k, *_ in FEATURES}
    for iso in dates:
        y, m, d = (int(v) for v in iso.split("-"))
        s = Solar.fromYmd(y, m, d)
        ln = s.getLunar()
        day = ln.getDay()
        out["lunar_month"].append(f"{abs(ln.getMonth()):02d}")
        out["moon"].append("1 New (1-7)" if day <= 7 else "2 Waxing (8-15)" if day <= 15 else "3 Waning (16-22)" if day <= 22 else "4 Dark (23-30)")
        out["year_animal"].append(ANIMAL.get(ln.getYearShengXiao(), ln.getYearShengXiao()))
        out["day_animal"].append(ANIMAL.get(ln.getDayShengXiao(), ln.getDayShengXiao()))
        out["day_element"].append(STEM_ELEMENT.get(ln.getDayGan(), ln.getDayGan()))
        out["mansion"].append(ln.getXiu())
        out["officer"].append(ln.getZhiXing())
        out["nine_star"].append(str(ln.getDayNineStar().getNumber()))
        out["path"].append(LUCK.get(ln.getDayTianShenLuck(), ln.getDayTianShenLuck()))
        out["western"].append(SIGN.get(s.getXingZuo(), s.getXingZuo()))
        out["weekday"].append(WEEKDAY[date(y, m, d).weekday()])
    return out


def _encode(labels: list[str]):
    names = sorted(set(labels))
    idx = np.array([names.index(v) for v in labels])
    keep = np.bincount(idx, minlength=len(names)) >= MIN_GROUP
    return names, idx, keep


def _chi2(G: np.ndarray, Y: np.ndarray) -> tuple[float, np.ndarray]:
    """Chi-square of the group x outcome table. G: (N, g) one-hot, Y: (N, k) counts per draw."""
    tab = G.T @ Y
    e = np.outer(tab.sum(1), tab.sum(0)) / tab.sum()
    return float(((tab - e) ** 2 / e).sum()), (tab - e) / np.sqrt(e)


def _fstat(G: np.ndarray, v: np.ndarray) -> float:
    n, g = G.sum(0), G.shape[1]
    means = (G.T @ v) / n
    between = (n * (means - v.mean()) ** 2).sum() / (g - 1)
    within = ((v - G @ means) ** 2).sum() / (len(v) - g)
    return float(between / within)


def _analyse(dates, Y, summary, summary_name, lucky_fn, expected_hit, perms, rng, col_labels) -> dict:
    labels = labels_for(dates)
    N = len(dates)
    cut = int(N * TRAIN_FRAC)
    tests, feats = [], []
    for key, name, about in FEATURES:
        names, idx, keep = _encode(labels[key])
        rows = keep[idx]
        used = [n for n, k in zip(names, keep) if k]
        if len(used) < 2:
            continue
        remap = np.cumsum(keep) - 1
        gi = remap[idx[rows]]
        G = np.eye(len(used), dtype=np.float32)[gi]
        Yk, vk = Y[rows].astype(np.float32), summary[rows].astype(np.float32)
        chi, z = _chi2(G, Yk)
        f = _fstat(G, vk)
        null_c, null_f = np.empty(perms), np.empty(perms)
        for p in range(perms):
            Gp = G[rng.permutation(len(G))]
            null_c[p] = _chi2(Gp, Yk)[0]
            null_f[p] = _fstat(Gp, vk)
        p_c, p_f = emp_p(chi, null_c), emp_p(f, null_f)
        tests.append(test(f"{key}:num", name, f"Do the numbers drawn differ by {name.lower()}?", chi, p_c, note="numbers"))
        tests.append(test(f"{key}:sum", name, f"Does the {summary_name} differ by {name.lower()}?", f, p_f, note=summary_name))
        ins, outs = lucky_fn(idx, len(names), cut)
        feats.append({
            "key": key, "name": name, "about": about, "groups": used,
            "n": np.bincount(gi, minlength=len(used)).astype(int).tolist(),
            "dropped": [n for n, k in zip(names, keep) if not k],
            "chi2": chi, "p_num": p_c, "f": f, "p_sum": p_f,
            "z": np.round(z, 2).tolist(),
            "in_sample": ins, "out_sample": outs,
        })
    finish(tests)
    q = {t["id"]: t["q_bh"] for t in tests}
    for ft in feats:
        ft["q_num"], ft["q_sum"] = q[f"{ft['key']}:num"], q[f"{ft['key']}:sum"]
    return {"tests": tests, "features": feats, "perms": perms, "expected_hit": expected_hit, "cols": col_labels,
            "summary_name": summary_name, "train_draws": cut, "test_draws": N - cut,
            "n_tests": len(tests), "n_flagged": int(sum(t["ok"] is False for t in tests)),
            "n_raw_005": int(sum(t["p"] < 0.05 for t in tests))}


def _folk_toto(ind: np.ndarray) -> list[dict]:
    """Numbers ending in 8 (prosperity) and in 4 (sounds like death): drawn as often as any others?"""
    out, n = [], len(ind)
    from scipy import stats as sps
    for digit, why in ((8, "lucky: 八 sounds like 發, to prosper"), (4, "unlucky: 四 sounds like 死, death")):
        s = [v for v in range(1, TOTO_N + 1) if v % 10 == digit]
        obs = int(ind[:, [v - 1 for v in s]].sum())
        m = len(s)
        mean = n * TOTO_K * m / TOTO_N
        var = n * TOTO_K * (m / TOTO_N) * (1 - m / TOTO_N) * (TOTO_N - TOTO_K) / (TOTO_N - 1)
        zz = (obs - mean) / np.sqrt(var)
        out.append({"what": f"Numbers ending in {digit} ({', '.join(map(str, s))})", "why": why, "observed": obs,
                    "expected": float(mean), "z": float(zz), "p": float(2 * sps.norm.sf(abs(zz)))})
    return out


def _folk_fourd(dig: np.ndarray) -> list[dict]:
    from scipy import stats as sps
    out, total = [], dig.size
    for digit, why in ((8, "lucky: 八 sounds like 發, to prosper"), (4, "unlucky: 四 sounds like 死, death")):
        obs = int((dig == digit).sum())
        mean, var = total / 10, total * 0.09
        zz = (obs - mean) / np.sqrt(var)
        out.append({"what": f"Digit {digit} among all winning digits", "why": why, "observed": obs, "expected": float(mean),
                    "z": float(zz), "p": float(2 * sps.norm.sf(abs(zz)))})
    return out


def analyse_toto(draws: list[dict], perms: int = 1000) -> dict:
    rng = np.random.default_rng(SEED + 9)
    main = toto_main(draws)
    ind = toto_indicator(main)

    def lucky(idx, g, cut):
        """Each group's six most-drawn numbers in training; average matches per draw in and out of sample."""
        tab = np.zeros((g, TOTO_N))
        np.add.at(tab, idx[:cut], ind[:cut])
        tab += rng.random(tab.shape) * 1e-6                  # break ties at random
        pick = np.zeros((g, TOTO_N), dtype=bool)
        np.put_along_axis(pick, np.argsort(-tab, axis=1)[:, :TOTO_K], True, axis=1)
        m = (pick[idx] & ind).sum(1)
        return float(m[:cut].mean()), float(m[cut:].mean())

    out = _analyse([d["draw_date"] for d in draws], ind, main.sum(1), "sum of the six numbers", lucky,
                   TOTO_K * TOTO_K / TOTO_N, perms, rng, [str(i) for i in range(1, 50)])
    out["folk"] = _folk_toto(ind)
    out["hit_unit"] = "numbers matched per draw by the group's six 'lucky numbers'"
    return out


def analyse_fourd(draws: list[dict], perms: int = 1000) -> dict:
    rng = np.random.default_rng(SEED + 10)
    kept = [d for d in draws if len(d["numbers"]) == 23]
    nums = fourd_all(kept)
    dig = digits_of(nums)                                              # (N,23,4)
    onehot = np.eye(10, dtype=np.float32)[dig].sum(1)                  # (N,4,10) digit counts per position
    Y = onehot.reshape(len(nums), 40)
    first = np.array([int(next(n for c, n in d["numbers"] if c == "first")) for d in kept])

    def lucky(idx, g, cut):
        """Each group's most common digit per position in training; share of digits it gets right."""
        tab = np.zeros((g, 4, 10))
        np.add.at(tab, idx[:cut], onehot[:cut])
        best = (tab + rng.random(tab.shape) * 1e-6).argmax(2)          # (g,4)
        hit = (dig == best[idx][:, None, :]).mean((1, 2))
        return float(hit[:cut].mean()), float(hit[cut:].mean())

    out = _analyse([d["draw_date"] for d in kept], Y, first, "1st prize number", lucky, 0.1, perms, rng,
                   [f"P{p + 1}:{d}" for p in range(4) for d in range(10)])
    out["folk"] = _folk_fourd(dig)
    out["hit_unit"] = "share of winning digits matched by the group's 'lucky digit' for each position"
    return out
