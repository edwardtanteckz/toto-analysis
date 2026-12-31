"""Seals for the picks: a fixed text per game and draw, its SHA-256, and an outside timestamp of that hash.

A seal proves the picks did not change afterwards. The timestamp proves when they existed, without trusting this site:
OpenTimestamps puts the hash into a Bitcoin block, whose date nobody here controls. Neither says the picks are any good.

    data/pick_seals.jsonl      one line per seal, only ever added to
    data/seals/<id>.txt        the exact sealed text
    data/seals/<id>.txt.ots    its proof, for the standard OpenTimestamps verifier (ots verify <id>.txt.ots)
    data/seals/status.json     which proofs have reached a Bitcoin block, and when

Once a draw is sealed, picks.ensure() no longer changes its picks. A replacement needs `make_picks.py --supersede
"reason"` before sales close: the old picks stay in the file and the new seal names the one it replaces. The picks are
public as soon as they are made, so no hidden salt is needed; the salt in the text is the number that seeded them.

    python -m analysis.seals show
    python -m analysis.seals check-append-only [--ref HEAD]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import sys
import urllib.request
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

from analysis import verdict

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "data" / "pick_seals.jsonl"
PROOFS = ROOT / "data" / "seals"
SGT = timezone(timedelta(hours=8))
SALES_CLOSE = time(18, 0)       # ordinary draws; special draws close later, so this is never too generous
FORMAT = 1
NAMES = {"toto": "TOTO", "fourd": "4D"}
CALENDARS = ("https://a.pool.opentimestamps.org", "https://b.pool.opentimestamps.org",
             "https://a.pool.eternitywall.com", "https://ots.btc.catallaxy.com")
BLOCK_API = "https://blockstream.info/api"
TIMEOUT = 15
log = logging.getLogger("seals")


class SealedError(Exception):
    """Someone tried to change the picks of a sealed draw."""


# ---------------------------------------------------------------- records
def closes(draw_date: str) -> datetime:
    return datetime.combine(date.fromisoformat(draw_date), SALES_CLOSE, SGT)


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load(path: Path | None = None) -> list[dict]:
    path = path or FILE
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def current(records: list[dict]) -> dict[tuple[str, str], dict]:
    """The seal in force per (game, draw date): the last one written."""
    return {(r["game"], r["draw_date"]): r for r in records}


def is_sealed(game: str, draw_date: str) -> bool:
    return (game, draw_date) in current(load())


def pick_line(game: str, set_no: int, lens: str, numbers) -> str:
    return f"{set_no} | {lens} | " + (" ".join(f"{n:02d}" for n in numbers) if game == "toto" else str(numbers))


def seal_text(game: str, draw_date: str, rows: list[dict], sealed_at: str, supersedes: str | None = None,
              reason: str | None = None) -> str:
    """The one fixed text form. Its first line names the format, so a later change of form is visible."""
    lines = [f"toto-analysis pick seal, format {FORMAT}", f"game: {NAMES[game]}", f"draw date: {draw_date}",
             f"picks made: {min(r['created_at'] for r in rows)}+08:00", f"sealed at: {sealed_at}",
             f"code: {verdict.code_version()}", f"seed salt: {rows[0]['salt']}"]
    if supersedes:
        lines += [f"replaces: {supersedes}", f"reason: {' '.join((reason or 'none given').split())}"]
    return "\n".join(lines + ["picks:"] + [pick_line(game, r["set_no"], r["lens"], r["numbers"]) for r in rows]) + "\n"


def picks_in(text: str) -> list[str]:
    """The pick lines of a sealed text."""
    return text.split("\npicks:\n", 1)[1].splitlines()


def _rows(conn, game: str, draw_date: str) -> list[dict]:
    return [dict(r, numbers=json.loads(r["numbers"])) for r in conn.execute(
        "SELECT * FROM picks WHERE game=? AND draw_date=? ORDER BY set_no", (game, draw_date))]


# ---------------------------------------------------------------- sealing
def seal(conn, game: str, draw_date, now: datetime | None = None, replace: str | None = None) -> dict | None:
    """Seal the stored picks of one draw. Returns the new record, or None when nothing needed sealing.

    replace: the reason for replacing an earlier seal. Without it, picks that differ from their seal are an error."""
    draw_date = draw_date if isinstance(draw_date, str) else draw_date.isoformat()
    now = now or verdict.sg_now()
    rows = _rows(conn, game, draw_date)
    if not rows:
        return None
    records = load()
    old = current(records).get((game, draw_date))
    if old:
        same = picks_in(old["text"]) == [pick_line(game, r["set_no"], r["lens"], r["numbers"]) for r in rows]
        if same:
            return None
        if replace is None:
            raise SealedError(f"{NAMES[game]} {draw_date}: the stored picks differ from the sealed ones ({old['id']})")
    stamp = now.isoformat(timespec="seconds")
    text = seal_text(game, draw_date, rows, stamp, old["id"] if old else None, replace)
    n = 1 + sum(r["game"] == game and r["draw_date"] == draw_date for r in records)
    rec = {"id": f"{game}-{draw_date}-{n}", "game": game, "draw_date": draw_date, "sealed_at": stamp,
           "late": now >= closes(draw_date), "replaces": old["id"] if old else None, "sha256": digest(text), "text": text}
    PROOFS.mkdir(parents=True, exist_ok=True)
    (PROOFS / f"{rec['id']}.txt").write_text(text, encoding="utf-8", newline="\n")
    verdict.append([rec], FILE)
    log.info("sealed %s: %s", rec["id"], rec["sha256"])
    return rec


def seal_next(conn, now: datetime | None = None) -> tuple[list[dict], list[str]]:
    """Seal every draw that has picks and no result yet. Returns (new seals, problems met)."""
    waiting = conn.execute("SELECT DISTINCT game, draw_date FROM picks WHERE result IS NULL ORDER BY draw_date, game").fetchall()
    new, problems = [], []
    for game, d in waiting:
        try:
            rec = seal(conn, game, d, now)
        except SealedError as e:
            problems.append(str(e))
            continue
        if rec:
            new.append(rec)
    return new, problems


# ---------------------------------------------------------------- outside timestamps
def _ots():
    """The OpenTimestamps library, or None when it is not installed (sealing still works without it)."""
    try:
        from opentimestamps.calendar import RemoteCalendar
        from opentimestamps.core import notary, op, serialize, timestamp
    except ImportError:
        return None
    return {"RemoteCalendar": RemoteCalendar, "notary": notary, "op": op, "serialize": serialize, "timestamp": timestamp}


def _proof(seal_id: str) -> Path:
    return PROOFS / f"{seal_id}.txt.ots"


def _write_proof(o, path: Path, detached) -> None:
    ctx = o["serialize"].BytesSerializationContext()
    detached.serialize(ctx)
    path.write_bytes(ctx.getbytes())


def _read_proof(o, path: Path):
    return o["timestamp"].DetachedTimestampFile.deserialize(o["serialize"].BytesDeserializationContext(path.read_bytes()))


def stamp_new() -> list[str]:
    """Send the hash of every unstamped seal of a coming draw to the public calendars. Returns the problems met."""
    now = verdict.sg_now()
    todo = [r for r in load() if not _proof(r["id"]).exists() and now < closes(r["draw_date"])]
    if not todo:
        return []
    o = _ots()
    if o is None:
        return ["the opentimestamps package is not installed, so new seals have no outside timestamp"]
    problems = []
    for r in todo:
        detached = o["timestamp"].DetachedTimestampFile(o["op"].OpSHA256(), o["timestamp"].Timestamp(bytes.fromhex(r["sha256"])))
        # A random suffix first, as the standard client does: the calendars never see the hash itself.
        root = detached.timestamp.ops.add(o["op"].OpAppend(os.urandom(16))).ops.add(o["op"].OpSHA256())
        reached = 0
        for url in CALENDARS:
            try:
                root.merge(o["RemoteCalendar"](url, user_agent="opentimestamps-python").submit(root.msg, timeout=TIMEOUT))
                reached += 1
            except Exception as e:
                log.warning("%s did not take %s: %s", url, r["id"], e)
        if reached:
            PROOFS.mkdir(parents=True, exist_ok=True)
            _write_proof(o, _proof(r["id"]), detached)
            log.info("stamped %s with %d of %d calendars", r["id"], reached, len(CALENDARS))
        else:
            problems.append(f"no timestamp calendar answered for {r['id']}")
    return problems


def _block(height: int) -> tuple[bytes, int]:
    """(merkle root as hashed, block time) of a Bitcoin block, from a public block explorer."""
    def get(path):
        req = urllib.request.Request(BLOCK_API + path, headers={"User-Agent": "opentimestamps-python"})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return resp.read().decode()
    b = json.loads(get("/block/" + get(f"/block-height/{height}").strip()))
    return bytes.fromhex(b["merkle_root"])[::-1], int(b["timestamp"])


def load_status() -> dict[str, dict]:
    p = PROOFS / "status.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def upgrade() -> tuple[bool, list[str]]:
    """Ask the calendars whether pending proofs have reached a Bitcoin block, and check that block.
    Returns (anything newly confirmed, problems met). A proof that is simply not ready yet is not a problem."""
    status = load_status()
    todo = [r for r in load() if _proof(r["id"]).exists() and r["id"] not in status]
    if not todo:
        return False, []
    o = _ots()
    if o is None:
        return False, ["the opentimestamps package is not installed, so pending timestamps were not checked"]
    Pending, Bitcoin = o["notary"].PendingAttestation, o["notary"].BitcoinBlockHeaderAttestation
    found, problems = False, []
    for r in todo:
        path = _proof(r["id"])
        detached = _read_proof(o, path)
        if detached.file_digest.hex() != r["sha256"]:
            problems.append(f"the proof file of {r['id']} is for a different text")
            continue
        if not any(isinstance(a, Bitcoin) for _, a in detached.timestamp.all_attestations()):
            for node in list(_pending_nodes(detached.timestamp, Pending)):
                for a in [a for a in node.attestations if isinstance(a, Pending)]:
                    if not _known(a.uri):
                        continue
                    try:
                        node.merge(o["RemoteCalendar"](a.uri, user_agent="opentimestamps-python").get_timestamp(node.msg, timeout=TIMEOUT))
                    except Exception as e:      # "not found" until the next Bitcoin block is made
                        log.info("%s: %s has no block yet (%s)", r["id"], a.uri, e)
        blocks = sorted(((a.height, msg) for msg, a in detached.timestamp.all_attestations() if isinstance(a, Bitcoin)),
                        key=lambda b: b[0])
        if not blocks:
            continue
        _write_proof(o, path, detached)
        height, msg = blocks[0]
        try:
            root, when = _block(height)
        except Exception as e:
            log.warning("could not read Bitcoin block %d: %s", height, e)
            continue
        if root != msg:
            problems.append(f"the proof of {r['id']} does not match Bitcoin block {height}")
            continue
        status[r["id"]] = {"block": height, "block_time": datetime.fromtimestamp(when, SGT).isoformat(timespec="seconds")}
        found = True
        log.info("%s is in Bitcoin block %d (%s)", r["id"], height, status[r["id"]]["block_time"])
    if found:
        (PROOFS / "status.json").write_text(json.dumps(status, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return found, problems


def _pending_nodes(ts, Pending):
    if any(isinstance(a, Pending) for a in ts.attestations):
        yield ts
    for child in ts.ops.values():
        yield from _pending_nodes(child, Pending)


def _known(uri: str) -> bool:
    """Only follow calendar addresses run by the operators we stamp with (a proof file could name any address)."""
    host = uri.split("//", 1)[-1].split("/", 1)[0].lower()
    return uri.startswith("https://") and host.endswith(("opentimestamps.org", "eternitywall.com", "catallaxy.com"))


def state(rec: dict, status: dict[str, dict]) -> str:
    """none (no proof file), pending, confirmed (in a block before sales closed) or late."""
    s = status.get(rec["id"])
    if s:
        return "confirmed" if datetime.fromisoformat(s["block_time"]) < closes(rec["draw_date"]) else "late"
    return "pending" if _proof(rec["id"]).exists() else "none"


def page_data() -> list[dict]:
    """Every seal with its proof state, for the pages and the data files (newest first)."""
    records, status = load(), load_status()
    replaced = {r["replaces"]: r["id"] for r in records if r["replaces"]}
    return [{**r, "replaced_by": replaced.get(r["id"]), "stamp": state(r, status), **status.get(r["id"], {})}
            for r in reversed(records)]


def run(conn) -> tuple[bool, list[str]]:
    """The daily job's step: seal, stamp, follow up. Returns (pages need a rebuild, problems to report)."""
    new, problems = seal_next(conn)
    changed = bool(new)
    had = {p.name for p in PROOFS.glob("*.ots")}
    problems += stamp_new()
    changed |= {p.name for p in PROOFS.glob("*.ots")} != had
    confirmed, more = upgrade()
    return changed or confirmed, problems + more


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("show")
    a = sub.add_parser("check-append-only")
    a.add_argument("--ref", default="HEAD")
    args = p.parse_args()
    if args.cmd == "show":
        for r in page_data():
            print(r["id"], r["sealed_at"], r["sha256"][:16], r["stamp"], r.get("block", ""))
        return
    problem = verdict.check_append_only(FILE, args.ref)
    if problem:
        sys.exit(problem)
    print("ok: the seal file only grew")


if __name__ == "__main__":
    main()
