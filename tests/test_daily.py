"""Scheduled attempts, late deployments and the separate owner alert."""

import datetime as dt
import json

import pytest

from dro import daily


@pytest.mark.parametrize("clock, day", [
    ("2026-12-16T00:00:00Z", ""),
    ("2026-12-16T02:29:07Z", ""),
    ("2026-12-16T06:59:59+01:00", ""),
    ("2026-12-16T06:00:00Z", "2026-12-16"),
    ("2026-12-16T06:40:27Z", "2026-12-16"),
    ("2026-12-17T00:59:59+01:00", "2026-12-16"),
])
def test_real_utc_time_controls_scheduled_attempts(tmp_path, clock, day):
    (tmp_path / "2026-12-15.json").touch()
    assert daily.pending_day(tmp_path, dt.datetime.fromisoformat(clock)) == day


@pytest.mark.parametrize("log", ["2026-12-16.json", "2026-12-16-2.json"])
def test_later_attempts_stop_after_any_run_today(tmp_path, log):
    (tmp_path / log).touch()
    assert not daily.pending_day(tmp_path, dt.datetime.fromisoformat("2026-12-16T17:23:00Z"))


def test_owner_alert_is_deduplicated_and_contains_only_public_details(monkeypatch):
    for key, value in {
        "GITHUB_REPOSITORY": "owner/Dro", "GITHUB_REPOSITORY_OWNER": "owner",
        "GITHUB_SERVER_URL": "https://github.com", "GITHUB_RUN_ID": "789",
        "GH_TOKEN": "private-token", "TELEGRAM_CHAT_ID": "private-chat",
    }.items():
        monkeypatch.setenv(key, value)
    created = []

    def titles(command, *, text):
        assert text and command[:2] == ["gh", "api"]
        assert "state=open&creator=github-actions%5Bbot%5D" in command[2]
        assert "--paginate" in command
        return "\n".join(issue["title"] for issue in created)

    def create(command, *, input, text, check):
        assert text and check and command[:5] == ["gh", "api", "repos/owner/Dro/issues", "--method", "POST"]
        assert "--input" in command and "private-" not in input + str(command)
        created.append(json.loads(input))

    monkeypatch.setattr(daily.subprocess, "check_output", titles)
    monkeypatch.setattr(daily.subprocess, "run", create)
    daily.alert_owner("2026-12-16")
    daily.alert_owner("2026-12-16")
    daily.alert_owner("2026-12-16-2")
    assert len(created) == 2
    assert created[1]["assignees"] == ["owner"]
    body = created[1]["body"]
    assert "2026-12-16-2" in body and "https://github.com/owner/Dro/actions/runs/789" in body
    assert "Check Pages and the Telegram channel first" in body and "#recover-a-missing-post" in body
    with pytest.raises(ValueError):
        daily.alert_owner("2026-12-17\n@another-user")
