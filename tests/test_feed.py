"""The data files: valid, dated, and equal to the records they come from."""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET

import pytest

import feeds
import report_pages
from analysis import seals, verdict

API = report_pages.REPORTS / feeds.FOLDER
JSON_FILES = [f for f in feeds.FILES if f.endswith(".json")]
SEAL = {"id": "toto-2027-01-01-1", "game": "toto", "draw_date": "2027-01-01", "sealed_at": "2026-12-31T14:00:00+08:00", "late": False,
        "replaces": None, "replaced_by": None, "sha256": "ab" * 32, "text": "t", "stamp": "pending"}


@pytest.fixture
def built(tmp_path):
    """The files built from the real verdict history, plus one correction and one seal."""
    history = verdict.load_history()
    fix = {"kind": "correction", "id": "c1", "corrects": history[0]["id"], "game": history[0]["game"],
           "recorded_at": "2027-01-01T00:00:00+08:00", "reason": "test"}
    vres = {"current": {g: verdict.last_record(g, history) for g in verdict.GAMES},
            "history": [r for r in history if r["kind"] == "verdict"], "corrections": {history[0]["id"]: [fix]}}
    picks_data = {"seals": [SEAL], "latest": {"toto": {"draw_no": 1}, "fourd": {"draw_no": 2}}, "fourd": {"next": None},
                  "toto": {"next": {"date": "2027-01-01", "sets": [{"lens": "Most common", "numbers": [1, 2, 3, 4, 5, 6], "rationale": ""}]}}}
    feeds.build(vres, picks_data, tmp_path)
    return vres, lambda name: json.loads((tmp_path / feeds.FOLDER / name).read_text(encoding="utf-8")), tmp_path / feeds.FOLDER


def test_every_described_file_is_written_and_nothing_else(built):
    assert {p.name for p in built[2].iterdir()} == set(feeds.FILES)


def test_the_verdict_is_the_recorded_one(built):
    vres, read, _ = built
    for game, got in read("verdict.json")["games"].items():
        rec = vres["current"][game]
        assert got == {**{k: rec[k] for k in ("state", "sentence", "draws", "flagged", "recorded_at", "method_version", "id")},
                       "label": verdict.STATES[rec["state"]]}


def test_the_history_holds_every_record_and_correction_newest_first(built):
    vres, read, _ = built
    got = read("verdict-history.json")["records"]
    assert got[0]["id"] == "c1" and {r["id"] for r in got[1:]} == {r["id"] for r in vres["history"]}
    assert [r["recorded_at"] for r in got] == sorted((r["recorded_at"] for r in got), reverse=True)


def test_the_coming_picks_carry_their_seal(built):
    games = built[1]("next-picks.json")["games"]
    assert games["fourd"] is None
    assert games["toto"]["picks"] == [{"method": "Most common", "numbers": [1, 2, 3, 4, 5, 6]}]
    assert games["toto"]["seal"]["sha256"] == SEAL["sha256"] and games["toto"]["seal"]["stamp"] == "pending"


def test_the_feed_has_one_item_per_change(built):
    items = ET.parse(built[2] / "verdict-changes.xml").getroot().findall("./channel/item")
    assert {i.findtext("guid") for i in items} == {r["id"] for r in built[0]["history"] if r["change"]}
    assert all(i.findtext("title") and i.findtext("pubDate") for i in items)


# ---------------------------------------------------------------- the published files. They may be a step behind the
# records (a run can stop between the two), so each entry is looked up by its id.
@pytest.mark.parametrize("name", JSON_FILES)
def test_published_header(name):
    d = json.loads((API / name).read_text(encoding="utf-8"))
    assert d["format"] == feeds.FORMAT and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+08:00", d["built_at"])
    assert set(d["data_to"]) == set(verdict.GAMES) and all(v["draw_date"] and v["draw_no"] for v in d["data_to"].values())


def test_published_values_match_their_records_and_the_home_page():
    records = {r["id"]: r for r in verdict.load_history()}
    home = (report_pages.REPORTS / "index.html").read_text(encoding="utf-8")
    for got in json.loads((API / "verdict.json").read_text(encoding="utf-8"))["games"].values():
        assert got["sentence"] == records[got["id"]]["sentence"] and got["draws"] == records[got["id"]]["draws"]
        assert f"{got['draws']['n']:,}" in home and got["label"] in home
    sealed = {r["id"]: r for r in seals.load()}
    for s in json.loads((API / "pick-seals.json").read_text(encoding="utf-8"))["seals"]:
        assert {k: s[k] for k in sealed[s["id"]]} == sealed[s["id"]]
