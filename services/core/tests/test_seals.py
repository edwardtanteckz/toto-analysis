"""Pick seals: a stable hash, sealed draws that cannot change, late marks, timestamps, and the checks a reader can run."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from datetime import date, datetime

import pytest

import verify_picks
from analysis import picks, seals, verdict
from jobs import results_alert
from sgpools import db
from toto_core.paths import DATA, REPO

DAY = "2027-01-04"
BEFORE, AFTER = datetime(2027, 1, 2, 9, 0, tzinfo=seals.SGT), datetime(2027, 1, 4, 18, 0, tzinfo=seals.SGT)
SETS = {"toto": [("Most common", [1, 8, 15, 22, 40, 49]), ("RL agent", [4, 9, 27, 35, 40, 44])],
        "fourd": [("Pure random", "0427"), ("RL agent", "2929")]}


@pytest.fixture
def store(tmp_path, monkeypatch):
    """A database with picks for one draw of each game, and an empty seal file."""
    monkeypatch.setattr(seals, "FILE", tmp_path / "pick_seals.jsonl")
    monkeypatch.setattr(seals, "PROOFS", tmp_path / "seals")
    monkeypatch.setattr(verdict, "sg_now", lambda: BEFORE)
    conn = db.connect(tmp_path / "t.db")
    with conn:
        for game, sets in SETS.items():
            conn.executemany("INSERT INTO picks (game, draw_date, set_no, lens, numbers, rationale, salt, created_at) VALUES (?,?,?,?,?,?,?,?)",
                             [(game, DAY, i, lens, json.dumps(n), "why", 0, "2027-01-02T08:59:00") for i, (lens, n) in enumerate(sets, 1)])
    yield conn
    conn.close()


def set_numbers(conn, game, set_no, numbers):
    with conn:
        conn.execute("UPDATE picks SET numbers=? WHERE game=? AND draw_date=? AND set_no=?", (json.dumps(numbers), game, DAY, set_no))


# ---------------------------------------------------------------- sealing
def test_every_coming_draw_is_sealed_once(store):
    new, problems = seals.seal_next(store)
    assert [r["id"] for r in new] == [f"fourd-{DAY}-1", f"toto-{DAY}-1"] and not problems
    assert seals.seal_next(store) == ([], [])
    assert len(seals.FILE.read_text().splitlines()) == 2


def test_the_text_and_its_hash_are_fixed():
    rows = [{"set_no": 1, "lens": "Most common", "numbers": [1, 8, 15, 22, 40, 49], "salt": 0, "created_at": "2027-01-02T08:59:00"}]
    text = seals.seal_text("toto", DAY, rows, "2027-01-02T09:00:00+08:00")
    lines = text.splitlines()
    lines[5] = "code: abc"
    assert lines == ["toto-analysis pick seal, format 1", "game: TOTO", f"draw date: {DAY}", "picks made: 2027-01-02T08:59:00+08:00",
                     "sealed at: 2027-01-02T09:00:00+08:00", "code: abc", "seed salt: 0", "picks:", "1 | Most common | 01 08 15 22 40 49"]
    assert seals.digest("\n".join(lines) + "\n") == "2681cfa57e6152e3f409cbb24ecb208feff61f97a2ce1561ea8ed9f0392ab9c8"


def test_a_seal_made_at_or_after_the_close_is_late(store):
    assert not seals.seal(store, "toto", DAY, BEFORE)["late"]
    assert seals.seal(store, "fourd", DAY, AFTER)["late"]


def test_changed_picks_are_reported_not_resealed(store):
    seals.seal_next(store)
    set_numbers(store, "toto", 1, [2, 8, 15, 22, 40, 49])
    new, problems = seals.seal_next(store)
    assert not new and len(problems) == 1 and f"TOTO {DAY}" in problems[0]


# ---------------------------------------------------------------- the lock
def test_a_sealed_draw_cannot_be_regenerated(store):
    seals.seal_next(store)
    kept = picks.get_picks(store, "toto", date.fromisoformat(DAY))
    with pytest.raises(seals.SealedError, match="sealed"):
        picks.ensure(store, "toto", date.fromisoformat(DAY), regenerate=True)
    assert picks.ensure(store, "toto", date.fromisoformat(DAY)) is False        # nor refreshed by a newer model
    assert picks.get_picks(store, "toto", date.fromisoformat(DAY)) == kept


def test_superseding_keeps_the_old_seal(store, monkeypatch):
    seals.seal_next(store)
    monkeypatch.setattr(picks, "next_toto_date", lambda conn: date.fromisoformat(DAY))
    monkeypatch.setattr(picks, "_toto_sets", lambda conn, d, salt: [{"lens": "Most common", "numbers": [3, 5, 7, 9, 11, 13], "rationale": "new"}])
    picks.ensure_next(store, regenerate=True, supersede="wrong  model", games=("toto",))
    old, new = [r for r in seals.load() if r["game"] == "toto"]
    assert new["replaces"] == old["id"] and "reason: wrong model" in new["text"] and "01 08 15 22 40 49" in old["text"]
    assert seals.picks_in(new["text"]) == ["1 | Most common | 03 05 07 09 11 13"]
    assert {r["id"]: r["replaced_by"] for r in seals.page_data()}[old["id"]] == new["id"]
    assert not verify_picks.problems(seals.load(), seals.PROOFS)


def test_nothing_is_replaced_after_sales_close(store, monkeypatch):
    seals.seal_next(store)
    monkeypatch.setattr(verdict, "sg_now", lambda: AFTER)
    with pytest.raises(seals.SealedError, match="closed"):
        picks.ensure(store, "toto", date.fromisoformat(DAY), regenerate=True, supersede="too late")


def test_the_alert_carries_the_start_of_the_seal(store):
    seals.seal_next(store)
    d = date.fromisoformat(DAY)
    msg = results_alert.upcoming_message(None, None, (d, picks.get_picks(store, "fourd", d)))
    code = seals.current(seals.load())[("fourd", DAY)]["sha256"][:16]
    assert code in msg.telegram and code in msg.slack


# ---------------------------------------------------------------- checking
def test_the_script_passes_good_seals_and_names_an_altered_draw(store, tmp_path):
    seals.seal_next(store)
    path = tmp_path / "copy.jsonl"
    shutil.copy(seals.FILE, path)
    run = lambda: subprocess.run([sys.executable, "-I", verify_picks.__file__, str(path)], capture_output=True, text=True)
    good = run()
    assert good.returncode == 0 and "2 seals match" in good.stdout
    path.write_text(path.read_text().replace("0427", "0428"))
    bad = run()
    assert bad.returncode == 1 and f"4D draw of {DAY}" in bad.stdout and "TOTO" not in bad.stdout


@pytest.mark.parametrize("change,words", [
    ({"draw_date": "2027-01-07"}, "draw date"), ({"sealed_at": "2027-01-01T09:00:00+08:00"}, "sealed at"), ({"late": True}, "late")])
def test_a_record_that_disagrees_with_its_text_fails(store, change, words):
    rec = seals.seal(store, "toto", DAY)
    assert any(words in why for why in verify_picks.check_record({**rec, **change}))


def test_the_database_and_text_files_are_checked_too(store, tmp_path):
    seals.seal_next(store)
    check = lambda: [why for _, why in verify_picks.problems(seals.load(), seals.PROOFS, tmp_path / "t.db")]
    assert check() == []
    set_numbers(store, "fourd", 2, "2920")
    assert check() == ["the picks in the database are not the sealed ones"]
    (seals.PROOFS / f"toto-{DAY}-1.txt").write_text("other")
    assert len(check()) == 2


def test_a_removed_seal_is_noticed(store):
    seals.seal(store, "toto", DAY)
    set_numbers(store, "toto", 1, [2, 8, 15, 22, 40, 49])
    seals.seal(store, "toto", DAY, replace="typo")
    assert not verify_picks.check_order(seals.load()) and verify_picks.check_order(seals.load()[1:])


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_browser_gives_the_same_answers(store):
    """The browser's seals.js against verify_picks.py: a good seal, an altered one, and picks that differ on the page."""
    seals.seal_next(store)
    good = {r["game"]: r for r in seals.load()}
    altered = {**good["fourd"], "text": good["fourd"]["text"].replace("0427", "0428")}
    shown = {g: [{"lens": lens, "numbers": n} for lens, n in sets] for g, sets in SETS.items()}
    cases = [[good["toto"], shown["toto"]], [good["fourd"], shown["fourd"]], [altered, shown["fourd"]],
             [{**good["toto"], "late": True}, None], [good["toto"], shown["toto"][:1]]]
    js = f"const S = require('./services/web/website/static/seals.js'); console.log(JSON.stringify({json.dumps(cases)}.map(([s, p]) => S.check(s, p))))"
    out = subprocess.run(["node", "-e", js], cwd=REPO, capture_output=True, text=True, check=True)
    got = [bool(x) for x in json.loads(out.stdout)]
    assert got == [False, False, True, True, True]
    assert got[:4] == [bool(verify_picks.check_record(s)) for s, _ in cases[:4]]


def test_an_edited_seal_file_fails_the_append_only_check(tmp_path, monkeypatch):
    git = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *a], cwd=tmp_path, check=True, capture_output=True)
    path = tmp_path / "seals.jsonl"
    path.write_text('{"a":1}\n')
    git("init"), git("add", "."), git("commit", "-m", "x")
    monkeypatch.setattr(verdict, "ROOT", tmp_path)
    path.write_text('{"a":1}\n{"a":2}\n')
    assert verdict.check_append_only(path) is None
    path.write_text('{"a":3}\n{"a":2}\n')
    assert "edited" in verdict.check_append_only(path)


def test_the_committed_seals_are_good():
    records = seals.load(DATA / "pick_seals.jsonl")
    assert not verify_picks.problems(records, DATA / "seals", DATA / "sgpools.db")


# ---------------------------------------------------------------- outside timestamps, with a stand-in for the servers
@pytest.fixture
def servers(monkeypatch):
    """Calendars that answer 'pending' until `ready`, then with a Bitcoin block holding exactly that hash."""
    pytest.importorskip("opentimestamps")
    lib, world = seals._ots(), {"up": True, "ready": False, "time": BEFORE, "root": None}
    from opentimestamps.core.timestamp import Timestamp

    class Calendar:
        def __init__(self, url, user_agent=None):
            self.url = url

        def submit(self, msg, timeout=None):
            if not world["up"]:
                raise OSError("down")
            t = Timestamp(msg)
            t.attestations.add(lib["notary"].PendingAttestation("https://alice.btc.calendar.opentimestamps.org"))
            return t

        def get_timestamp(self, msg, timeout=None):
            if not world["ready"]:
                raise KeyError("not yet")
            t = Timestamp(msg)
            t.attestations.add(lib["notary"].BitcoinBlockHeaderAttestation(900_000))
            world["root"] = world["root"] or msg
            return t

    monkeypatch.setattr(seals, "_ots", lambda: {**lib, "RemoteCalendar": Calendar})
    monkeypatch.setattr(seals, "_block", lambda h: (world["root"], int(world["time"].timestamp())))
    return world


def test_a_stamp_goes_from_pending_to_confirmed(store, servers):
    rec = seals.seal(store, "toto", DAY)
    assert seals.state(rec, seals.load_status()) == "none"
    assert seals.stamp_new() == [] and seals.stamp_new() == []
    assert seals.upgrade() == (False, []) and seals.page_data()[0]["stamp"] == "pending"
    servers["ready"] = True
    assert seals.upgrade() == (True, [])
    assert seals.page_data()[0]["stamp"] == "confirmed" and seals.page_data()[0]["block"] == 900_000
    assert seals.upgrade() == (False, [])                   # done, not asked again


def test_a_block_after_the_close_is_late(store, servers):
    seals.seal(store, "toto", DAY)
    seals.stamp_new()
    servers.update(ready=True, time=AFTER)
    seals.upgrade()
    assert seals.page_data()[0]["stamp"] == "late"


def test_a_block_that_does_not_hold_the_hash_is_refused(store, servers):
    seals.seal(store, "toto", DAY)
    seals.stamp_new()
    servers.update(ready=True, root=b"\0" * 32)
    found, problems = seals.upgrade()
    assert not found and "does not match" in problems[0] and seals.page_data()[0]["stamp"] == "pending"


def test_servers_that_are_down_are_reported_and_tried_again(store, servers):
    servers["up"] = False
    changed, problems = seals.run(store)
    assert changed and len(problems) == 2 and all("no timestamp calendar" in p for p in problems)   # sealed all the same
    servers["up"] = True
    assert seals.run(store) == (True, [])
