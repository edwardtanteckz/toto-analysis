#!/usr/bin/env python3
"""Check the sealed picks yourself. Needs only Python: no packages, no network, nothing else from this repository.

    python verify_picks.py                          # the seal file in this folder, its text files and the database
    python verify_picks.py pick-seals.json          # the copy published on the site (api/pick-seals.json)

For every sealed draw it recomputes the SHA-256 of the sealed text and compares it with the recorded one, checks that
the draw, time and "late" mark in the record are the ones in the text, and that replaced seals are still there. With
the database it also checks that the picks stored and scored are the sealed ones. Any mismatch is named and the script
exits with an error.

This proves the picks did not change since they were sealed. When they were sealed is proved by the .ots file beside
each text: `ots verify data/seals/<id>.txt.ots` with the standard OpenTimestamps client (pip install opentimestamps-client).
"""
import hashlib
import json
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAMES = {"toto": "TOTO", "fourd": "4D"}
SALES_CLOSE_HOUR = 18           # Singapore time, on the day of the draw


def read(path):
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".jsonl":
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    data = json.loads(text)
    return list(reversed(data["seals"]))        # published newest first


def check_record(r):
    """What is wrong with one seal on its own."""
    if hashlib.sha256(r["text"].encode("utf-8")).hexdigest() != r["sha256"]:
        return ["the sealed text does not match its SHA-256"]
    bad = []
    head, _, _ = r["text"].partition("\npicks:\n")
    fields = dict(line.split(": ", 1) for line in head.splitlines()[1:])
    for name, want in (("game", NAMES[r["game"]]), ("draw date", r["draw_date"]), ("sealed at", r["sealed_at"])):
        if fields.get(name) != want:
            bad.append(f'the record says {name} "{want}" but the sealed text says "{fields.get(name)}"')
    if fields.get("replaces") != r["replaces"]:
        bad.append("the seal it replaces differs from the sealed text")
    close = datetime.fromisoformat(r["draw_date"]).replace(hour=SALES_CLOSE_HOUR, tzinfo=timezone(timedelta(hours=8)))
    if (datetime.fromisoformat(r["sealed_at"]) >= close) != r["late"]:
        bad.append('the "late" mark is wrong')
    return bad


def check_order(records):
    """Replaced seals must still be there, and a draw may only be sealed again by naming the seal it replaces."""
    last, bad = {}, []
    for r in records:
        key = (r["game"], r["draw_date"])
        if r["replaces"] != last.get(key):
            bad.append((r, f"it should replace {last.get(key)} but names {r['replaces']}"))
        last[key] = r["id"]
    return bad


def check_files(records, folder):
    return [(r, "its text file is missing or different") for r in records
            if not (folder / f"{r['id']}.txt").exists()
            or (folder / f"{r['id']}.txt").read_bytes() != r["text"].encode("utf-8")]


def check_db(records, path):
    """The picks in the database are the ones in the seal in force."""
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    bad = []
    for r in {(r["game"], r["draw_date"]): r for r in records}.values():
        rows = conn.execute("SELECT set_no, lens, numbers FROM picks WHERE game=? AND draw_date=? ORDER BY set_no",
                            (r["game"], r["draw_date"])).fetchall()
        stored = []
        for no, lens, numbers in rows:
            n = json.loads(numbers)
            stored.append(f"{no} | {lens} | " + (" ".join(f"{x:02d}" for x in n) if r["game"] == "toto" else n))
        if stored != r["text"].partition("\npicks:\n")[2].splitlines():
            bad.append((r, "the picks in the database are not the sealed ones"))
    conn.close()
    return bad


def problems(records, folder=None, database=None):
    bad = [(r, why) for r in records for why in check_record(r)] + check_order(records)
    if folder:
        bad += check_files(records, folder)
    if database:
        bad += check_db(records, database)
    return bad


def main():
    if len(sys.argv) > 2 or sys.argv[1:] in (["-h"], ["--help"]):
        print(__doc__)
        return 0
    if sys.argv[1:]:
        path, folder, database = Path(sys.argv[1]), None, None
    else:
        path, folder, database = HERE / "data" / "pick_seals.jsonl", HERE / "data" / "seals", HERE / "data" / "sgpools.db"
    if not path.exists():
        print(f"No seal file at {path}")
        return 0 if not sys.argv[1:] else 1
    records = read(path)
    bad = problems(records, folder, database if database and database.exists() else None)
    for r, why in bad:
        print(f"MISMATCH  {NAMES.get(r['game'], r['game'])} draw of {r['draw_date']} ({r['id']}): {why}")
    if bad:
        return 1
    late = sum(r["late"] for r in records)
    print(f"ok: {len(records)} seals match" + (f", {late} of them made after sales closed" if late else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
