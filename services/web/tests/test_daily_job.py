"""The daily job: what it rebuilds, and that one failing step never stops the others."""
from __future__ import annotations

from contextlib import nullcontext

import pytest

import daily_job


@pytest.fixture
def job(monkeypatch):
    """A job whose steps only note that they ran. Each value can be changed by the test."""
    ran, world = [], {"added": {"toto": 0, "fourd": 0}, "new_picks": False, "sealed": (False, []), "seal_counts": [1, 1], "problems": []}

    def note(name, value=lambda: None):
        def run(*_a, **_k):
            ran.append(name)
            out = value()
            if isinstance(out, Exception):
                raise out
            return out
        return run
    monkeypatch.setattr(daily_job.db, "session", lambda: nullcontext())
    monkeypatch.setattr(daily_job.update_db, "update", note("update", lambda: world["added"]))
    monkeypatch.setattr(daily_job.picks, "score_past", note("score"))
    monkeypatch.setattr(daily_job.picks, "ensure_next", note("picks", lambda: ({}, world["new_picks"])))
    monkeypatch.setattr(daily_job.seals, "run", note("seal", lambda: world["sealed"]))
    monkeypatch.setattr(daily_job.seals, "load", lambda: [0] * world["seal_counts"].pop(0))
    monkeypatch.setattr(daily_job.build, "daily_pages", note("pages", lambda: {}))
    monkeypatch.setattr(daily_job.build, "missing", lambda pages: False)
    monkeypatch.setattr(daily_job.core, "problems", lambda res: world["problems"])
    monkeypatch.setattr(daily_job.deep, "build", note("deep"))
    monkeypatch.setattr(daily_job.results_alert, "run", note("alert"))
    return daily_job.Job(), world, ran


def test_nothing_new_rebuilds_nothing(job):
    j, _, ran = job
    assert j.run() == [] and ran == ["update", "score", "picks", "seal", "alert"]


@pytest.mark.parametrize("change,pages", [
    ({"added": {"toto": 1, "fourd": 0}}, ["pages", "deep"]), ({"new_picks": True}, ["pages"]), ({"sealed": (True, [])}, ["pages"])])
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
