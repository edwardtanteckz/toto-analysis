"""The daily job: what it rebuilds, and that one failing step never stops the others."""
from __future__ import annotations

import json
import re
from contextlib import nullcontext

import pytest

import daily_job
from sgpools import db
from toto_core.paths import REPO
from website import build, deep


@pytest.fixture
def job(monkeypatch):
    """A job whose steps only note that they ran. Each value can be changed by the test."""
    ran, world = [], {"added": {"toto": 0, "fourd": 0}, "unread": [], "new_picks": False, "sealed": (False, []), "seal_counts": [1, 1], "problems": [],
                       "pages_behind": False, "deep_behind": False}

    def note(name, value=lambda: None):
        def run(*_a, **_k):
            ran.append(name)
            out = value()
            if isinstance(out, Exception):
                raise out
            return out
        return run
    monkeypatch.setattr(daily_job.db, "session", lambda: nullcontext())
    monkeypatch.setattr(daily_job.update_db, "update", note("update", lambda: world["added"] if isinstance(world["added"], Exception) else (world["added"], world["unread"])))
    monkeypatch.setattr(daily_job.picks, "score_past", note("score"))
    monkeypatch.setattr(daily_job.picks, "ensure_next", note("picks", lambda: ({}, world["new_picks"])))
    monkeypatch.setattr(daily_job.seals, "run", note("seal", lambda: world["sealed"]))
    monkeypatch.setattr(daily_job.seals, "load", lambda: [0] * world["seal_counts"].pop(0))
    monkeypatch.setattr(daily_job.build, "daily_pages", note("pages", lambda: {}))
    monkeypatch.setattr(daily_job.build, "missing", lambda pages: False)
    monkeypatch.setattr(daily_job.db, "newest_dates", lambda conn: {})
    monkeypatch.setattr(daily_job.build, "behind", lambda newest: world["pages_behind"])
    monkeypatch.setattr(daily_job.deep, "behind", lambda newest: world["deep_behind"])
    monkeypatch.setattr(daily_job.core, "problems", lambda res: world["problems"])
    monkeypatch.setattr(daily_job.deep, "build", note("deep"))
    monkeypatch.setattr(daily_job.results_alert, "run", note("alert"))
    return daily_job.Job(), world, ran


def test_nothing_new_rebuilds_nothing(job):
    j, _, ran = job
    assert j.run() == [] and ran == ["update", "score", "picks", "seal", "alert"]


@pytest.mark.parametrize("change,pages", [
    ({"added": {"toto": 1, "fourd": 0}}, ["pages", "deep"]), ({"new_picks": True}, ["pages"]), ({"sealed": (True, [])}, ["pages"]),
    ({"pages_behind": True}, ["pages"]), ({"deep_behind": True}, ["deep"])])   # the build failed in an earlier run
def test_what_is_new_decides_what_is_rebuilt(job, change, pages):
    j, world, ran = job
    world.update(change)
    assert j.run() == [] and [r for r in ran if r in ("pages", "deep")] == pages


def test_picks_sealed_by_the_alert_reach_the_pages(job):
    j, world, ran = job
    world["seal_counts"] = [1, 2]
    j.run()
    assert ran[-2:] == ["alert", "pages"]


def test_a_failing_step_is_reported_and_the_rest_still_runs(job):
    j, world, ran = job
    world.update(added=RuntimeError("site down"), new_picks=True, sealed=(False, ["no server answered"]), problems=["Data check failed"])
    errors = j.run()
    assert ran == ["update", "score", "picks", "seal", "pages", "alert"]
    assert errors[0].startswith("Database update failed") and "site down" in errors[0]
    assert errors[1:] == ["Pick seals: no server answered", "Data check failed"]


def test_a_past_draw_that_cannot_be_read_is_reported(job):
    j, world, _ = job
    world["unread"] = ["TOTO draw 1 is listed but could not be read"]
    assert j.run() == world["unread"]


@pytest.fixture
def sent(monkeypatch, tmp_path):
    messages, real = [], db.session
    monkeypatch.setattr(daily_job.db, "session", lambda: real(tmp_path / "t.db"))
    monkeypatch.setattr(daily_job.notify, "send_text", messages.append)
    return messages


def test_a_problem_is_sent_once_a_day(sent):
    daily_job.report(["site down"])
    daily_job.report(["site down", "bad page"])
    daily_job.report(["site down", "bad page"])
    assert len(sent) == 2 and "site down" in sent[0]
    assert "bad page" in sent[1] and "site down" not in sent[1]


def test_a_problem_that_could_not_be_sent_is_tried_again(sent, monkeypatch):
    with monkeypatch.context() as m, pytest.raises(OSError):
        m.setattr(daily_job.notify, "send_text", lambda _: (_ for _ in ()).throw(OSError("offline")))
        daily_job.report(["site down"])
    daily_job.report(["site down"])
    assert len(sent) == 1


def test_a_broken_database_does_not_stop_the_message(sent, monkeypatch):
    monkeypatch.setattr(daily_job.db, "session", lambda: (_ for _ in ()).throw(OSError("disk")))
    with pytest.raises(OSError):
        daily_job.report(["Database update failed"])
    assert len(sent) == 1


def test_a_queued_run_starts_from_what_the_run_before_it_saved():
    """GitHub fixes a run's commit when it is queued, so the workflow must ask for the branch itself."""
    assert "ref: ${{ github.ref_name }}" in (REPO / ".github/workflows/daily.yml").read_text()


def test_pages_are_behind_until_they_show_the_last_stored_draw(tmp_path):
    newest = {"toto": "2027-01-04", "fourd": "2027-01-03"}
    (tmp_path / "api").mkdir()
    assert build.behind(newest, tmp_path) and deep.behind(newest, tmp_path)          # nothing built yet
    for toto, behind in (("2027-01-01", True), ("2027-01-04", False)):
        days = {"toto": toto, "fourd": "2027-01-03"}
        (tmp_path / "api/latest-draws.json").write_text(json.dumps({"data_to": {g: {"draw_date": d} for g, d in days.items()}}))
        (tmp_path / "deep.html").write_text(f"const DEEP = {json.dumps({g: {'last_date': d} for g, d in days.items()})};")
        assert build.behind(newest, tmp_path) == deep.behind(newest, tmp_path) == behind


def test_a_run_lands_late_in_the_evening_whatever_the_delay():
    """GitHub has started runs up to 10 hours late. One must still land between 10pm and midnight."""
    starts = []
    for minute, hours in re.findall(r'cron: "(\d+) ([\d-]+) \* \* \*"', (REPO / ".github/workflows/daily.yml").read_text()):
        first, _, last = hours.partition("-")
        starts += [(h + 8) * 60 + int(minute) for h in range(int(first), int(last or first) + 1)]  # Singapore time
    for delay in range(0, 10 * 60 + 1):
        assert any(22 * 60 <= s + delay < 24 * 60 for s in starts), f"no evening run with a delay of {delay} minutes"
