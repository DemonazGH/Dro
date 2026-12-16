"""Scheduled attempts, late deployments and the separate owner alert."""

import datetime as dt
import json

import pytest

from dro import daily, owner_alert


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


@pytest.fixture
def inbox(monkeypatch, capsys):
    secret, channel, owner = "test-secret", -100123456789, 81234567
    for key, value in {
        "TELEGRAM_BOT_TOKEN": secret, "TELEGRAM_CHAT_ID": "@dro_flycorp", "GITHUB_RUN_ID": "789",
        "ALERT_MODE": "test", "STEM": "", "SITE_RESULT": "",
    }.items():
        monkeypatch.setenv(key, value)
    creator = {"status": "creator", "user": {"id": owner, "is_bot": False, "first_name": "PrivateName"}}
    private = {"type": "private", "id": owner}
    api = {
        "channel": {"type": "channel", "username": "dro_flycorp", "id": channel},
        "admins": [{"status": "administrator", "user": {"id": 123, "is_bot": False}}, creator],
        "private": private, "receipt": {"message_id": 42, "chat": private.copy()},
        "reads": [], "sent": [],
    }
    expected = [("getChat", "@dro_flycorp", "channel"), ("getChatAdministrators", channel, "admins"),
                ("getChat", owner, "private")]

    def ask(token, method, payload, opener=None):
        if len(api["reads"]) == len(expected):
            pytest.fail("Unexpected extra Telegram request")
        wanted, chat, field = expected[len(api["reads"])]
        if token != secret or method != wanted or payload != {"chat_id": chat}:
            pytest.fail("Unexpected Telegram method or chat")
        api["reads"].append(field)
        if api[field] is None:
            raise owner_alert.telegram.TelegramError(f"{token} {owner} PrivateName")
        return api[field]

    def send(token, method, body, content_type, opener=None):
        payload = json.loads(body)
        api["sent"].append(payload["text"])
        assert token == secret and method == "sendMessage" and content_type == "application/json"
        assert api["reads"] == ["channel", "admins", "private"] and payload["chat_id"] == owner
        if api["receipt"] is None:
            raise owner_alert.telegram.TelegramError(f"{token} {owner} PrivateName", passing=True)
        return {"ok": True, "result": api["receipt"]}

    monkeypatch.setattr(owner_alert.telegram, "ask", ask)
    monkeypatch.setattr(owner_alert.telegram, "call_once", send)
    yield api
    out, err = capsys.readouterr()
    for value in (secret, str(channel), str(owner), "PrivateName"):
        assert value not in out + err


@pytest.mark.parametrize("mode", ["verify", "test"])
def test_only_test_mode_sends_a_private_probe(inbox, monkeypatch, mode):
    monkeypatch.setenv("ALERT_MODE", mode)
    assert owner_alert.main() == 0
    assert inbox["reads"] == ["channel", "admins", "private"]
    assert len(inbox["sent"]) == (1 if mode == "test" else 0)


@pytest.mark.parametrize("result, service", [("failure", "Pages"), ("success", "Telegram")])
def test_private_alert_identifies_failed_stage_and_recovery(inbox, monkeypatch, result, service):
    monkeypatch.setenv("ALERT_MODE", "alert")
    monkeypatch.setenv("STEM", "2026-12-16-2")
    monkeypatch.setenv("SITE_RESULT", result)
    assert owner_alert.main() == 0
    body, = inbox["sent"]
    assert "2026-12-16-2" in body and service in body
    assert "https://github.com/DemonazGH/Dro/actions/runs/789" in body
    assert "#recover-a-missing-post" in body or "/actions/workflows/publish.yml" in body


@pytest.mark.parametrize("key, value", [
    ("TELEGRAM_BOT_TOKEN", None), ("TELEGRAM_CHAT_ID", ""), ("ALERT_MODE", "send"),
    ("STEM", "2026-12-16\n@another-user"), ("SITE_RESULT", "skipped"), ("GITHUB_RUN_ID", "../123"),
])
def test_invalid_alert_configuration_stops_before_telegram(inbox, monkeypatch, key, value):
    monkeypatch.setenv("ALERT_MODE", "alert")
    monkeypatch.setenv("STEM", "2026-12-16")
    monkeypatch.setenv("SITE_RESULT", "failure")
    if value is None:
        monkeypatch.delenv(key)
    else:
        monkeypatch.setenv(key, value)
    assert owner_alert.main() == 1
    assert not inbox["reads"] and not inbox["sent"]


@pytest.mark.parametrize("field, change", [
    ("channel", {"username": "other"}), ("channel", {"type": "group"}), ("channel", {"id": 123}),
    ("user", {"is_bot": True}), ("user", {"id": True}), ("user", {"id": -123}),
    ("private", {"type": "group"}), ("private", {"id": 123}),
])
def test_unverified_recipient_never_gets_a_message(inbox, field, change):
    target = inbox["admins"][-1]["user"] if field == "user" else inbox[field]
    target.update(change)
    assert owner_alert.main() == 1
    assert not inbox["sent"]


@pytest.mark.parametrize("count", [0, 2])
def test_no_fallback_to_other_administrators(inbox, count):
    creator = inbox["admins"].pop()
    inbox["admins"].extend([creator] * count)
    assert owner_alert.main() == 1
    assert inbox["reads"] == ["channel", "admins"] and not inbox["sent"]


def test_private_chat_lookup_error_is_redacted(inbox):
    inbox["private"] = None
    assert owner_alert.main() == 1
    assert not inbox["sent"]


@pytest.mark.parametrize("failure", ["error", "missing", "group", "wrong_id"])
def test_uncertain_receipt_never_causes_a_second_send(inbox, failure):
    if failure == "error":
        inbox["receipt"] = None
    elif failure == "missing":
        del inbox["receipt"]["message_id"]
    elif failure == "group":
        inbox["receipt"]["chat"]["type"] = "group"
    else:
        inbox["receipt"]["chat"]["id"] = 123
    assert owner_alert.main() == 1
    assert len(inbox["sent"]) == 1
