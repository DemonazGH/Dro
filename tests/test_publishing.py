"""Offline tests of the Pages, Telegram and reviewed question boundaries."""

import io
import json
import urllib.error
from email import policy
from email.parser import BytesParser
from pathlib import Path

import pytest

from dro import add_questions, delivery, publish, repeat, telegram
from dro.logs import NOTES_MARKER
from dro.publish import send_telegram as real_send_telegram


@pytest.mark.parametrize("stem", ["../draft", "2026-02-29", "2026-11-12-0", "2026-11-12-1", "2026-11-12.md"])
def test_target_must_be_a_real_run_identifier(stem):
    with pytest.raises(ValueError):
        delivery.permalink(stem)


def test_deployed_page_must_match_the_exact_run():
    stem = "2026-11-12-4"
    url = delivery.permalink(stem)
    assert url == "https://demonazgh.github.io/Dro/decisions/2026-11-12-4/"
    attempts = iter([(404, stem), (200, "2026-11-12"), (200, stem)])

    def serve(request, timeout):
        assert request.full_url == url
        status, found = next(attempts)
        reply = io.BytesIO(f'<meta content="{found}" name="dro-run">'.encode())
        reply.status = status
        reply.geturl = lambda: url
        return reply

    pauses = []
    delivery.wait_for_page(stem, opener=serve, sleep=pauses.append)
    assert pauses == [5, 10]


def test_unavailable_page_stops_delivery_after_bounded_wait():
    def offline(*args, **kwargs):
        raise TimeoutError

    pauses = []
    with pytest.raises(RuntimeError, match="deployment"):
        delivery.wait_for_page("2026-11-13", opener=offline, sleep=pauses.append)
    assert pauses == [5, 10, 20, 40, 60]


@pytest.fixture
def draft(tmp_path):
    name = "2026-11-12-4.md"
    saved = tmp_path / name
    saved.write_bytes((Path(__file__).resolve().parents[1] / "runs" / name).read_bytes())
    saved.with_suffix(".png").write_bytes(b"activity")
    return saved


@pytest.fixture
def ledger(monkeypatch):
    events = []
    statuses = []

    def capture(*command):
        assert "test-token" not in command
        if command[0] == "git":
            assert command[-1].endswith("2026-11-12-4.json")
            return "a" * 40
        assert command[:2] == ("gh", "api")
        assert "dro/telegram/2026-11-12-4" in " ".join(command)
        if "--paginate" in command:
            return "\n".join(statuses)
        state = next(arg.split("=")[1] for arg in command if arg.startswith("state="))
        statuses.insert(0, state)
        events.append(state)
        return ""

    monkeypatch.setattr(delivery, "_read", capture)
    monkeypatch.setattr(publish, "wait_for_page", lambda stem: events.append(stem))
    monkeypatch.setattr(publish, "send_telegram", lambda *args: pytest.fail("No network calls in tests"))
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "@example")
    return events


def test_only_the_requested_run_is_sent_even_with_newer_posts(draft, ledger, monkeypatch):
    (draft.parent / "2026-11-13.md").write_text("different post", encoding="utf-8")

    def send(text, photo, token, chat, opener):
        assert NOTES_MARKER not in text and "Log:" not in text
        assert delivery.permalink(draft.stem) in text
        assert text.endswith("It is not alive and it cannot read.")
        assert photo == draft.with_suffix(".png")
        ledger.append("send")
        return ["sendPhoto"]

    monkeypatch.setattr(publish, "send_telegram", send)
    args = ["--runs", str(draft.parent), "--stem", draft.stem, "--once"]
    assert publish.main(args) == 0
    assert publish.main(args) == 0
    assert publish.main([*args, "--retry"]) == 0
    assert ledger == [draft.stem, "pending", "send", "success"]


def test_manual_recovery_after_a_failed_send_needs_confirmation(draft, ledger, monkeypatch):
    def refused(*args):
        raise publish.TelegramError("failure")

    monkeypatch.setattr(publish, "send_telegram", refused)
    args = [str(draft), "--once"]
    assert publish.main(args) == 1
    assert publish.main(args) == 1
    assert ledger == [draft.stem, "pending", "failure"]
    monkeypatch.setattr(publish, "send_telegram", lambda *args: ["sendPhoto"])
    assert publish.main([*args, "--retry"]) == 0
    assert ledger[-3:] == [draft.stem, "pending", "success"]


def test_interrupted_send_cannot_be_automatically_replayed(draft, ledger):
    receipt = delivery.Receipt(draft)
    receipt.mark("pending")
    assert publish.main([str(draft), "--once"]) == 1
    assert ledger == ["pending"]


@pytest.mark.parametrize("day", ["", "2026-11-13"])
def test_schedule_rechecks_time_after_pages_and_leaves_manual_recovery_available(draft, ledger, monkeypatch, day):
    def after_pages():
        assert ledger == [draft.stem]
        return day

    monkeypatch.setattr(publish, "scheduled_day", after_pages)
    args = [str(draft), "--once"]
    assert publish.main([*args, "--scheduled"]) == 1
    assert ledger == [draft.stem]
    monkeypatch.setattr(publish, "send_telegram", lambda *args: ["sendPhoto"])
    assert publish.main([*args, "--retry"]) == 0
    assert ledger == [draft.stem, draft.stem, "pending", "success"]


def test_scheduled_delivery_uses_exact_run_and_existing_receipt(draft, ledger, monkeypatch):
    monkeypatch.setattr(publish, "scheduled_day", lambda: "2026-11-12")
    monkeypatch.setattr(publish, "send_telegram", lambda *args: ["sendPhoto"])
    args = [str(draft), "--once", "--scheduled"]
    assert publish.main(args) == 0
    assert publish.main(args) == 0
    assert ledger == [draft.stem, "pending", "success"]


def test_telegram_retry_cannot_start_after_utc_midnight(draft, ledger, monkeypatch):
    day = draft.stem[:10]

    def fail(request, timeout):
        ledger.append("attempt")
        raise urllib.error.URLError("temporary outage")

    def cross_midnight(seconds):
        nonlocal day
        assert seconds == 5
        day = ""

    monkeypatch.setattr(publish, "scheduled_day", lambda: day)
    monkeypatch.setattr(publish, "send_telegram", real_send_telegram)
    monkeypatch.setattr(publish.urllib.request, "urlopen", fail)
    monkeypatch.setattr(telegram.time, "sleep", cross_midnight)
    assert publish.main([str(draft), "--once", "--scheduled"]) == 1
    assert ledger == [draft.stem, "pending", "attempt", "failure"]


def test_no_delivery_without_verified_page_or_footer(draft, ledger, monkeypatch):
    def stale(stem):
        raise RuntimeError("no live page")

    monkeypatch.setattr(publish, "wait_for_page", stale)
    assert publish.main([str(draft), "--once"]) == 1
    assert not ledger
    draft.write_text("A post with no disclosure.", encoding="utf-8")
    with pytest.raises(ValueError, match="disclosure"):
        publish.linked_post(draft)


@pytest.mark.parametrize("kind", ["photo", "long", "no-photo"])
def test_daily_demo_button_keeps_one_message_and_the_decision_link(draft, ledger, monkeypatch, kind):
    if kind == "long":
        draft.write_text("Long text " * 120 + draft.read_text(encoding="utf-8"), encoding="utf-8")
    elif kind == "no-photo":
        draft.with_suffix(".png").unlink()
    requests = []

    def capture(request, timeout):
        requests.append(request)
        return io.BytesIO(b'{"ok":true}')

    monkeypatch.setattr(publish, "send_telegram", real_send_telegram)
    monkeypatch.setattr(publish.urllib.request, "urlopen", capture)
    assert publish.main([str(draft), "--once"]) == 0
    assert ledger == [draft.stem, "pending", "success"]
    request, = requests
    if kind == "photo":
        assert request.full_url.endswith("/sendPhoto")
        header = f"Content-Type: {request.get_header('Content-type')}\r\n\r\n".encode()
        parts = BytesParser(policy=policy.default).parsebytes(header + request.data)
        fields = {p.get_param("name", header="content-disposition"): p.get_payload(decode=True)
                  for p in parts.iter_parts()}
        assert fields["photo"] == b"activity"
        text = fields["caption"].decode()
        markup = json.loads(fields["reply_markup"])
    else:
        assert request.full_url.endswith("/sendMessage")
        payload = json.loads(request.data)
        text, markup = payload["text"], payload["reply_markup"]
    assert text == publish.linked_post(draft)
    assert delivery.permalink(draft.stem) in text and NOTES_MARKER not in text
    assert markup == {"inline_keyboard": [[{
        "text": "Try the interactive demo", "url": "https://demonazgh.github.io/Dro/interactive/?lang=en"
    }]]}


def test_long_linked_post_sends_once_with_full_disclosure(draft, ledger, monkeypatch):
    draft.write_text("Long text " * 120 + draft.read_text(encoding="utf-8"), encoding="utf-8")

    def send(text, photo, token, chat, opener):
        assert photo is None
        assert len(text) > 1024 and "Done by the rig:" in text
        return ["sendMessage"]

    monkeypatch.setattr(publish, "send_telegram", send)
    assert publish.main([str(draft), "--once"]) == 0
    assert ledger == [draft.stem, "pending", "success"]


def test_reviewed_input_parsing():
    assert add_questions.candidates("Which?", "one", "two", "") == [("Which?", "one", "two")]
    for bad in ([], [["A?", "a", ""]], [["A?", "a", "a"]], [["A?", "../pic.png", "b"]],
                [["A?", "a", "b"]] * 6, [["A?", "a", "b\n::command"]], [["A?", 1, 2]]):
        with pytest.raises(ValueError):
            add_questions.candidates("", "", "", json.dumps(bad))
    with pytest.raises(ValueError):
        add_questions.candidates("A?", "a", "b", "[]")


def test_batch_shares_a_graph_and_checks_both_wins_and_margins(tmp_path, monkeypatch):
    queue = tmp_path / "questions.json"
    queue.write_text("[]", encoding="utf-8")
    loaded, measured = [], []
    graph = tmp_path / "network"
    network = object()

    def load(path):
        loaded.append(path)
        return network

    def simulate(net, a, b, runs):
        assert net == network and runs == 20
        measured.append(a)
        wins = {"merge": 16, "retry": 15, "patch": 20}[a]
        high = 6 if a == "patch" else 7
        return [
            dict(choice=("a" if i < wins else "b"), toward_a=high if i < wins else 2,
                 toward_b=2 if i < wins else high, input_a=8, input_b=6, by_input="a")
            for i in range(runs)
        ]

    monkeypatch.setattr(add_questions, "load", load)
    monkeypatch.setattr(add_questions.repeat, "run", simulate)
    batch = json.dumps([["Merge?", "merge", "rebase"], ["Retry?", "retry", "abort"],
                        ["Flip?", "rebase", "merge"], ["Patch?", "patch", "rebuild"]])
    rows = add_questions.candidates("", "", "", batch)
    assert add_questions.measure(rows, queue, graph) == 1
    assert loaded == [graph] and measured == ["merge", "retry", "patch"]
    accepted, = json.loads(queue.read_text(encoding="utf-8"))
    assert accepted["question"] == "Merge?" and "16 of 20" in accepted["repeatability"]
    assert add_questions.measure(rows[:1], queue, graph) == 0
    assert loaded == [graph]


def test_repeat_cli_keeps_measurement_separate_from_queue_screening(tmp_path, monkeypatch, capsys):
    queue = tmp_path / "questions.json"
    args = ["--a", "patch", "--b", "rebuild"]
    add = ["--add-to", str(queue), "--question", "Patch or rebuild?"]
    monkeypatch.setattr(repeat, "load", lambda path: pytest.fail("validated before loading"))
    for number in ("1", "19", "21"):
        with pytest.raises(SystemExit) as error:
            repeat.main([*args, *add, "--runs", number])
        assert error.value.code == 2

    rows = [dict(seed=n * 10, choice="a", toward_a=1, toward_b=0, input_a=8, input_b=6, by_input="a")
            for n in range(1, 21)]
    monkeypatch.setattr(repeat, "load", lambda path: object())
    monkeypatch.setattr(repeat, "run", lambda graph, a, b, runs: rows[:runs])
    assert repeat.main([*args, "--runs", "2"]) == 0
    assert "patch won 2 of 2 runs" in capsys.readouterr().out
    assert repeat.repeats(repeat.summary(rows))
    assert repeat.main([*args, *add]) == 0
    assert "At least 11 such wins are required" in capsys.readouterr().out
    assert not queue.exists()
    for row in rows[:11]:
        row["toward_a"] = 5
    assert repeat.main([*args, *add]) == 0
    assert "5 spikes in 11 of 20 runs" in json.loads(queue.read_text(encoding="utf-8"))[0]["repeatability"]
