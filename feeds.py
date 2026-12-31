"""The site's data files: the same values the pages show, as JSON at addresses that stay the same, plus an RSS feed.

    api/verdict.json           the current verdict for both games
    api/verdict-history.json   every recorded verdict and correction, newest first
    api/latest-draws.json      the newest TOTO and 4D results
    api/next-picks.json        the picks for the coming draws, with their seals
    api/pick-seals.json        every pick seal and its outside timestamp (input for verify_picks.py)
    api/verdict-changes.xml    RSS: one item each time a verdict changes

Every JSON file carries "format" (it goes up when a field is removed or changes meaning; new fields can appear at any
time), "built_at" and "data_to", the last draw behind it, so a stale copy is easy to spot. eda_report.build() writes them.
"""
from __future__ import annotations

import html
import json
from datetime import datetime
from email.utils import format_datetime
from pathlib import Path

from analysis import verdict

FORMAT = 1
SITE = "https://edwardtanteckz.github.io/toto-analysis/"
FOLDER = "api"
NAMES = {"toto": "TOTO", "fourd": "4D"}

# file -> what it holds, in the words of the methods page
FILES = {
    "verdict.json": "The current verdict for each game: state, the sentence shown on the site, draws covered, flagged tests and when it was recorded.",
    "verdict-history.json": "Every recorded verdict and correction, newest first, exactly as stored.",
    "latest-draws.json": "The newest TOTO and 4D results, with TOTO share amounts and winning shares per prize group.",
    "next-picks.json": "The picks for the coming draws, each with its seal.",
    "pick-seals.json": "Every pick seal: the sealed text, its SHA-256 and the state of its outside timestamp.",
    "verdict-changes.xml": "RSS feed with one item each time a verdict changes.",
}


def _seal(s: dict | None) -> dict | None:
    return s and {k: s.get(k) for k in ("id", "sha256", "sealed_at", "late", "stamp", "block", "block_time")}


def documents(vres: dict, picks_data: dict) -> dict[str, dict]:
    """File name -> content, without the shared header fields."""
    cur, seals = vres["current"], picks_data["seals"]
    in_force = {(s["game"], s["draw_date"]): s for s in reversed(seals)}
    draws, coming = {}, {}
    for g in verdict.GAMES:
        last = picks_data["latest"][g]
        draws[g] = last
        nxt = picks_data[g]["next"]
        coming[g] = nxt and {"draw_date": nxt["date"], "picks": [{"method": s["lens"], "numbers": s["numbers"]} for s in nxt["sets"]],
                             "seal": _seal(in_force.get((g, nxt["date"])))}
    fixes = [c for cs in vres["corrections"].values() for c in cs]
    return {
        "verdict.json": {"games": {g: {
            "state": r["state"], "label": verdict.STATES[r["state"]], "sentence": r["sentence"], "draws": r["draws"],
            "flagged": r["flagged"], "recorded_at": r["recorded_at"], "method_version": r["method_version"], "id": r["id"],
        } for g, r in cur.items()}},
        "verdict-history.json": {"records": sorted(vres["history"] + fixes, key=lambda r: r["recorded_at"], reverse=True)},
        "latest-draws.json": {"games": draws},
        "next-picks.json": {"games": coming, "note": "Every pick has the same odds; none can raise the chance of winning."},
        "pick-seals.json": {"seals": seals},
    }


def rss(vres: dict, built: datetime) -> str:
    """One item per verdict record that changed something, newest first."""
    items = []
    for r in sorted((r for r in vres["history"] if r["change"]), key=lambda r: r["recorded_at"], reverse=True)[:50]:
        text = f"{r['sentence']} {r['change']}"
        items.append(f"<item><title>{html.escape(NAMES[r['game']] + ': ' + verdict.STATES[r['state']])}</title>"
                     f"<link>{SITE}verdict.html#{'toto' if r['game'] == 'toto' else '4d'}</link>"
                     f"<guid isPermaLink=\"false\">{html.escape(r['id'])}</guid>"
                     f"<pubDate>{format_datetime(datetime.fromisoformat(r['recorded_at']))}</pubDate>"
                     f"<description>{html.escape(text)}</description></item>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>'
            f"<title>Toto Analyzer: verdict changes</title><link>{SITE}</link>"
            f'<atom:link href="{SITE}{FOLDER}/verdict-changes.xml" rel="self" type="application/rss+xml"/>'
            "<description>One item each time the fairness verdict for TOTO or 4D changes.</description>"
            f"<lastBuildDate>{format_datetime(built)}</lastBuildDate>\n" + "\n".join(items) + "\n</channel></rss>\n")


def build(vres: dict, picks_data: dict, out_dir: Path) -> list[Path]:
    built = verdict.sg_now().replace(microsecond=0)
    folder = out_dir / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    data_to = {g: {"draw_no": r["draws"]["last_no"], "draw_date": r["draws"]["last_date"]} for g, r in vres["current"].items()}
    outs = []
    for name, doc in documents(vres, picks_data).items():
        head = {"format": FORMAT, "about": FILES[name], "built_at": built.isoformat(), "data_to": data_to, "site": SITE}
        path = folder / name
        path.write_text(json.dumps(head | doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        outs.append(path)
    path = folder / "verdict-changes.xml"
    path.write_text(rss(vres, built), encoding="utf-8")
    return outs + [path]
