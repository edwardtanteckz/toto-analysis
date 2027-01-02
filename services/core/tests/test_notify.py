"""Messages: a channel that got one never gets it twice because another channel failed."""
from __future__ import annotations

from datetime import date, datetime

import pytest

from jobs import results_alert
from sgpools import db, notify

MSG = notify.Message.plain("hello")


@pytest.fixture
def channels(monkeypatch):
    """Telegram works, Slack does not."""
    got = []

    def down(_text):
        raise RuntimeError("down")
    monkeypatch.setattr(notify, "channels", lambda: ["telegram", "slack"])
    monkeypatch.setattr(notify, "_send_telegram", got.append)
    monkeypatch.setattr(notify, "_send_slack", down)
    return got


def test_a_failed_channel_is_named_and_the_other_still_gets_the_message(channels):
    assert notify.send(MSG) == (["telegram"], ["slack: down"]) and channels == ["hello"]


def test_reaching_no_channel_is_an_error(channels, monkeypatch):
    monkeypatch.setattr(notify, "channels", lambda: ["slack"])
    with pytest.raises(RuntimeError, match="slack: down"):
        notify.send(MSG)


def test_an_alert_that_reached_one_channel_is_not_sent_again(channels, monkeypatch, tmp_path):
    connect, path, day = db.connect, tmp_path / "t.db", date(2027, 1, 2)
    monkeypatch.setattr(db, "connect", lambda p=path: connect(p))
    with db.session(path) as conn, conn:
        conn.execute("INSERT INTO fourd_draws VALUES (1, ?, '1234', '2345', '3456', '')", (day.isoformat(),))
    monkeypatch.setattr(results_alert, "build_message", lambda *a, **k: MSG)
    monkeypatch.setattr(results_alert.picks, "score_past", lambda conn: 0)
    monkeypatch.setattr(results_alert.seals, "stamp_new", lambda: [])
    now = datetime(2027, 1, 2, 22, 30)
    with pytest.raises(RuntimeError, match="did not reach slack"):
        results_alert.run(now=now)
    assert results_alert.run(now=now) == 0 and channels == ["hello"]
