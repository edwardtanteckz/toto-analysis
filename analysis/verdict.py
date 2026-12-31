"""The fairness verdict: one fixed rule for many tests, and an append-only history of every verdict.

The rule (method version METHOD_VERSION, see METHOD_CHANGES):
  * Only a small fixed set of tests counts toward the verdict (VERDICT_TESTS). Every other test on the site
    (other EDA tests, other filter scopes, the deep tests page) is exploratory and never changes the verdict.
  * Each game gets half the 5% false-alarm budget. Within a game the p-values are Holm-adjusted and doubled,
    so "adjusted p < 0.05" in any of the 11 tests happens by chance in at most 5% of runs on fair draws.
  * A flagged test becomes evidence only if it stays flagged after at least CONFIRM_NEW_DRAWS more draws.
    Two runs on almost the same draws are not independent, so the repeat must come with new draws.
  * States: no_evidence, watch (flagged but not yet repeated), evidence, not_updated (data check failed).
  * The sentence comes from these rules only. It never says "proven fair": small biases need very long
    histories to show (see analysis/calibration.py for the smallest bias each test would probably catch).

History: data/verdicts.jsonl, one JSON record per line, only ever appended. A record is added when a game's
data, verdict state or method version changes. A correction never edits an old record; it is a new
record that points at it (python -m analysis.verdict correct <record-id> "<reason>").

    python -m analysis.verdict show                 # the history, newest last
    python -m analysis.verdict correct ID "reason"  # add a correction beside an old record
    python -m analysis.verdict check-append-only    # fail if data/verdicts.jsonl changed anything but its end
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HISTORY = ROOT / "data" / "verdicts.jsonl"

METHOD_VERSION = 1
METHOD_CHANGES = [  # dated, newest last; a record keeps the method version it was made with
    {"version": 1, "date": "2026-12-31",
     "text": "First fixed verdict rule: 6 TOTO and 5 4D tests on all draws, Holm adjustment within each game "
             "with half the 5% budget each, and a flag must repeat after 26 new TOTO or 39 new 4D draws."},
]
ALPHA = 0.05
GAMES = ("toto", "fourd")
LABEL = {"toto": "TOTO", "fourd": "4D"}
# The tests that count, by the ids analysis/stats.py gives them (all-data scope).
VERDICT_TESTS = {
    "toto": ("chi2", "max_count", "min_count", "lag1", "gap_chi2", "ks_sum"),
    "fourd": ("pos_chi2", "max_dev", "pattern", "repeats", "runs_first"),
}
CONFIRM_NEW_DRAWS = {"toto": 26, "fourd": 39}  # about 13 weeks of draws
STATES = {
    "no_evidence": "No evidence of bias",
    "watch": "Unusual result, waiting to repeat",
    "evidence": "Evidence of bias",
    "not_updated": "Not updated: data check failed",
}


# ---------------------------------------------------------------- the rule
def holm(pvals: list[float]) -> list[float]:
    """Holm step-down adjusted p-values (family-wise error control, valid under any dependence)."""
    m = len(pvals)
    order = sorted(range(m), key=lambda i: pvals[i])
    adj = [0.0] * m
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, (m - rank) * pvals[i])
        adj[i] = min(1.0, running)
    return adj


def adjust(pvals: list[float]) -> list[float]:
    """The verdict's adjusted p: Holm within the game, doubled because each game has half the budget."""
    return [min(1.0, 2 * q) for q in holm(pvals)]


def verdict_tests(game: str, tests: list[dict]) -> list[dict]:
    """The tests that count, in VERDICT_TESTS order, with the adjusted p and the flag."""
    by_id = {t["id"]: t for t in tests}
    missing = [i for i in VERDICT_TESTS[game] if i not in by_id or by_id[i].get("p") is None]
    if missing:
        raise ValueError(f"{game}: verdict tests missing from the analysis: {missing}")
    rows = [by_id[i] for i in VERDICT_TESTS[game]]
    adj = adjust([float(t["p"]) for t in rows])
    return [{"id": t["id"], "name": t["name"], "question": t.get("question", ""),
             "stat": t.get("stat"), "p": float(t["p"]), "p_adj": a, "flagged": a < ALPHA}
            for t, a in zip(rows, adj)]


def _streak_start(game: str, test_id: str, history: list[dict]) -> dict | None:
    """Oldest record in the unbroken run of this game's records (same method) that flagged test_id."""
    start = None
    for rec in reversed([r for r in history if r.get("kind") == "verdict" and r["game"] == game]):
        if rec["method_version"] != METHOD_VERSION:
            break
        if rec["state"] == "not_updated":
            continue
        if any(t["id"] == test_id and t["flagged"] for t in rec["tests"]):
            start = rec
        else:
            break
    return start


def decide(game: str, tests: list[dict], last_draw_no: int, history: list[dict]) -> tuple[str, list[dict]]:
    """State from this run's verdict tests and the earlier records. Returns (state, flagged tests with
    'confirmed' and 'since_draw' set)."""
    flagged = [dict(t) for t in tests if t["flagged"]]
    if not flagged:
        return "no_evidence", []
    for t in flagged:
        start = _streak_start(game, t["id"], history)
        t["since_draw"] = start["draws"]["last_no"] if start else last_draw_no
        t["confirmed"] = last_draw_no - t["since_draw"] >= CONFIRM_NEW_DRAWS[game]
    return ("evidence" if any(t["confirmed"] for t in flagged) else "watch"), flagged


def fmt_date(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%-d %b %Y")


def sentence(game: str, state: str, n: int, last_date: str, flagged: list[dict], check: str = "",
             last_good: dict | None = None, last_no: int = 0) -> str:
    """The verdict in one plain sentence, from fixed rules."""
    g, upto = LABEL[game], f"{n:,} draws up to {fmt_date(last_date)}"
    if state == "no_evidence":
        return f"{g}: No evidence of bias in {upto}."
    if state == "not_updated":
        prev = f" The last verdict was: {last_good['sentence']}" if last_good else ""
        return f"{g}: Not updated: data check failed ({check}).{prev}"
    names = ", ".join(t["name"] for t in flagged)
    if state == "watch":
        need = min(CONFIRM_NEW_DRAWS[game] - (last_no - t["since_draw"]) for t in flagged)
        return (f"{g}: An unusual result in {upto} ({names}). It counts as evidence only if it is still "
                f"unusual after {need} more draws.")
    confirmed = ", ".join(t["name"] for t in flagged if t["confirmed"])
    return f"{g}: Evidence of bias in {upto}: {confirmed} stayed unusual over {CONFIRM_NEW_DRAWS[game]}+ new draws."


# ---------------------------------------------------------------- records
def sg_now() -> datetime:
    return datetime.now(timezone(timedelta(hours=8)))


def code_version() -> str:
    sha = os.environ.get("GITHUB_SHA")
    if sha:
        return sha[:12]
    try:
        out = subprocess.run(["git", "rev-parse", "--short=12", "HEAD"], cwd=ROOT, capture_output=True, text=True, timeout=10)
        return out.stdout.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def data_hash(game: str, draws: list[dict]) -> str:
    """sha256 of the draws the verdict used, in one fixed text format (first 16 hex digits)."""
    h = hashlib.sha256()
    for d in draws:
        if game == "toto":
            line = f"{d['draw_no']},{d['draw_date']},{','.join(str(d[f'n{i}']) for i in range(1, 7))},{d['additional']}"
        else:
            line = f"{d['draw_no']},{d['draw_date']}," + ",".join(f"{c}:{n}" for c, n in d["numbers"])
        h.update(line.encode() + b"\n")
    return h.hexdigest()[:16]


def load_history(path: Path = HISTORY) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def append(records: list[dict], path: Path = HISTORY) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, separators=(",", ":"), sort_keys=True) + "\n")


def last_record(game: str, history: list[dict], good: bool = False) -> dict | None:
    for r in reversed(history):
        if r.get("kind") == "verdict" and r["game"] == game and (not good or r["state"] != "not_updated"):
            return r
    return None


def _change_reason(prev: dict | None, rec: dict) -> str | None:
    if prev is None:
        return "First verdict recorded."
    if prev["method_version"] != rec["method_version"]:
        ch = next((c for c in METHOD_CHANGES if c["version"] == rec["method_version"]), None)
        return f"Method changed to version {rec['method_version']}" + (f": {ch['text']}" if ch else ".")
    if prev["state"] == rec["state"]:
        return None
    if rec["state"] == "not_updated":
        return f"Data check failed: {rec['check']}."
    was = {t["id"] for t in prev.get("tests", []) if t["flagged"]}
    now = {t["id"] for t in rec["tests"] if t["flagged"]}
    names = {t["id"]: t["name"] for t in rec["tests"]}
    parts = []
    if now - was:
        parts.append("now unusual: " + ", ".join(names[i] for i in sorted(now - was)))
    if was - now:
        parts.append("no longer unusual: " + ", ".join(names.get(i, i) for i in sorted(was - now)))
    if prev["state"] == "watch" and rec["state"] == "evidence":
        parts.append(f"the flag repeated after {CONFIRM_NEW_DRAWS[rec['game']]}+ new draws")
    if prev["state"] == "not_updated":
        parts.append("the data check passed again")
    return f"{STATES[prev['state']]} → {STATES[rec['state']]}" + (f" ({'; '.join(parts)})." if parts else ".")


def evaluate(game: str, draws: list[dict], tests: list[dict] | None, check_failures: list[dict],
             history: list[dict]) -> dict:
    """This run's verdict record for one game (not yet appended). tests: the all-data analysis tests, or
    None when the data check failed and the analysis was not trusted."""
    from analysis import datacheck  # local import keeps this module light for the CLI

    first, last = draws[0], draws[-1]
    rec = {
        "kind": "verdict", "game": game, "recorded_at": sg_now().isoformat(timespec="seconds"),
        "method_version": METHOD_VERSION, "code_version": code_version(), "data_hash": data_hash(game, draws),
        "draws": {"n": len(draws), "first_no": first["draw_no"], "last_no": last["draw_no"],
                  "first_date": first["draw_date"], "last_date": last["draw_date"]},
        "check": datacheck.summary(check_failures) if check_failures else "",
    }
    if check_failures or tests is None:
        rec.update(state="not_updated", tests=[], flagged=[])
        rec["sentence"] = sentence(game, "not_updated", len(draws), last["draw_date"], [], rec["check"] or "no analysis",
                                   last_record(game, history, good=True))
    else:
        vt = verdict_tests(game, tests)
        state, flagged = decide(game, vt, last["draw_no"], history)
        rec.update(state=state, tests=vt, flagged=[{"id": t["id"], "since_draw": t["since_draw"],
                                                     "confirmed": t["confirmed"]} for t in flagged])
        rec["sentence"] = sentence(game, state, len(draws), last["draw_date"], flagged, last_no=last["draw_no"])
    rec["id"] = f"{game}-{last['draw_no']}-m{METHOD_VERSION}-{rec['data_hash'][:8]}-{rec['state']}"
    rec["change"] = _change_reason(last_record(game, history), rec)
    return rec


def should_append(rec: dict, history: list[dict]) -> bool:
    prev = last_record(rec["game"], history)
    return prev is None or any(prev[k] != rec[k] for k in ("data_hash", "state", "method_version"))


def update(results: dict[str, dict], path: Path = HISTORY, write: bool = True) -> dict:
    """results: game -> {"draws", "tests", "check"}. Appends changed records; returns
    {"current": {game: record}, "history": [...], "corrections": {record_id: [corrections]}}."""
    history = load_history(path)
    current, new = {}, []
    for game in GAMES:
        r = results[game]
        rec = evaluate(game, r["draws"], r["tests"], r["check"], history + new)
        if should_append(rec, history + new):
            new.append(rec)
        else:
            rec = last_record(game, history + new)
        current[game] = rec
    if new and write:
        append(new, path)
    full = history + new
    return {"current": current, "history": [r for r in full if r.get("kind") == "verdict"],
            "corrections": corrections(full)}


def corrections(history: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for r in history:
        if r.get("kind") == "correction":
            out.setdefault(r["corrects"], []).append(r)
    return out


def correct(record_id: str, reason: str, path: Path = HISTORY) -> dict:
    history = load_history(path)
    target = next((r for r in history if r.get("id") == record_id), None)
    if target is None:
        raise SystemExit(f"no record with id {record_id}")
    rec = {"kind": "correction", "id": f"correction-{record_id}-{len(corrections(history).get(record_id, [])) + 1}",
           "corrects": record_id, "game": target["game"], "recorded_at": sg_now().isoformat(timespec="seconds"),
           "code_version": code_version(), "reason": reason}
    append([rec], path)
    return rec


def check_append_only(path: Path = HISTORY, ref: str = "HEAD") -> str | None:
    """None if the file only grew since `ref` (or is new); else what changed."""
    rel = path.relative_to(ROOT).as_posix()
    old = subprocess.run(["git", "show", f"{ref}:{rel}"], cwd=ROOT, capture_output=True, text=True)
    if old.returncode != 0:
        return None  # not committed yet
    now = path.read_text(encoding="utf-8") if path.exists() else ""
    if not now.startswith(old.stdout):
        return f"{rel} was edited, not appended to: earlier records must never change"
    return None


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("show")
    c = sub.add_parser("correct")
    c.add_argument("record_id")
    c.add_argument("reason")
    a = sub.add_parser("check-append-only")
    a.add_argument("--ref", default="HEAD")
    args = p.parse_args()
    if args.cmd == "show":
        for r in load_history():
            print(r["recorded_at"], r["id"], "|", r.get("sentence") or r.get("reason"))
    elif args.cmd == "correct":
        print(json.dumps(correct(args.record_id, args.reason)))
    else:
        problem = check_append_only(ref=args.ref)
        if problem:
            sys.exit(problem)
        print("ok: verdict history only grew")


if __name__ == "__main__":
    main()
