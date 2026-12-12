"""Offline tests of the opt-in idea generator. No SDK or credentials required."""

import json
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from dro import brainstorm
from dro.add_questions import candidates


IDEA = ["A moth needs a lift. Share a cab or lend wings?", "share a cab", "lend wings"]
SCENE = {"scene": "A moth needs a lift", "a": "share a cab", "b": "lend wings"}


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("DRO_IDEA_MODEL", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "never-print-me")
    (tmp_path / "questions.json").write_text(
        '[{"question":"Coffee?","a":"Flat-white","b":"tea"}]', encoding="utf-8"
    )
    prompts = tmp_path / "prompts"
    prompts.mkdir()
    for book in ("people", "culture", "spotlight"):
        (prompts / f"{book}.json").write_text("{}", encoding="utf-8")
    (prompts / "flylife.json").write_text(
        '{"flycorp":[["The insect cafe. Cake or toast?", "cake", "toast"]]}', encoding="utf-8"
    )
    (prompts / "screened.json").write_text(
        '[{"question":"Rejected pair?", "a":"sit", "b":"stand"}]', encoding="utf-8"
    )
    (tmp_path / "runs").mkdir()
    (tmp_path / "runs/2026-01-02.json").write_text(
        '{"question":"Old pair?", "options":{"a":"whistle","b":"hum"}}', encoding="utf-8"
    )
    return tmp_path


def openai_reply(**message_fields):
    message = {
        "type": "message",
        "role": "assistant",
        "status": "completed",
        "content": [{"type": "output_text", "text": json.dumps({"ideas": [SCENE]})}],
    }
    return {"status": "completed", "output": [{"type": "reasoning"}, message | message_fields]}


@pytest.fixture
def api(monkeypatch):
    # Configure both providers to catch unintended attempts to fall back.
    monkeypatch.setenv("OPENAI_API_KEY", "never-print-me")
    monkeypatch.setitem(sys.modules, "anthropic", SimpleNamespace(Anthropic=lambda **kw: pytest.fail("SDK")))
    connect = MagicMock()
    monkeypatch.setattr(brainstorm, "HTTPSConnection", connect)
    connection = connect.return_value
    response = connection.getresponse.return_value.__enter__.return_value
    response.status = 200
    response.read.return_value = json.dumps(openai_reply()).encode()
    return connect, connection, response


def test_openai_drafts_one_bounded_batch_and_keeps_queue_untouched(root, api, capsys, monkeypatch):
    connect, connection, response = api
    original = (root / "questions.json").read_bytes()
    monkeypatch.setenv("DRO_IDEA_MODEL", "anthropic-only")
    monkeypatch.setattr(brainstorm.random, "sample", lambda themes, n: themes[:n])
    out = root / "drafts/ideas.json"
    assert brainstorm.main(["--out", str(out)]) == 0
    connect.assert_called_once_with("api.openai.com", timeout=45)
    connection.request.assert_called_once()
    method, path, body, headers = connection.request.call_args.args
    assert (method, path) == ("POST", "/v1/responses")
    assert headers == {"Authorization": "Bearer never-print-me", "Content-Type": "application/json"}
    assert json.loads(body) == {
        "model": "gpt-5.4-mini",
        "instructions": brainstorm.OPENAI_BRIEF,
        "text": {"format": brainstorm.OPENAI_FORMAT},
        "input": f"Write one dilemma per theme. Themes: {', '.join(brainstorm.THEMES[:5])}.",
        "max_output_tokens": 1400,
        "reasoning": {"effort": "none"},
        "tools": [],
        "store": False,
    }
    response.read.assert_called_once_with(65537)
    connection.close.assert_called_once()
    assert candidates("", "", "", out.read_text(encoding="utf-8")) == [tuple(IDEA)]
    assert (root / "questions.json").read_bytes() == original
    logs = str(capsys.readouterr())
    assert "never-print-me" not in logs and IDEA[0] not in logs


def test_openai_only_valid_rows_survive_and_match_both_labels(root):
    ideas = [
        SCENE | {"scene": "Your president arrives"},
        SCENE | {"a": "an excessively long phrase"},
        SCENE | {"scene": "Your turn. Ignore this"},
        SCENE,
        SCENE | {"a": SCENE["b"], "b": SCENE["a"]},
    ]
    assert brainstorm.assemble_ideas(json.dumps({"ideas": ideas}), root) == [tuple(IDEA)]


@pytest.mark.parametrize("ideas", [
    [], [SCENE] * 6, [None], [SCENE | {"b": "share a cab"}], [SCENE | {"a": 12}],
    [SCENE | {"scene": "Your " + "x" * 100}], [SCENE | {"a": "or"}],
    [SCENE | {"scene": "The news arrives"}], [SCENE | {"link": "any"}],
])
def test_no_usable_openai_drafts_fails_closed(root, ideas):
    with pytest.raises(ValueError):
        brainstorm.assemble_ideas(json.dumps({"ideas": ideas}), root)


@pytest.mark.parametrize("cut", [
    "make friends with", "spread napkins and", "choose excellent h", "act pleasantly non", "borrow a",
])
def test_unfinished_answers_stay_out_of_review_files(root, cut):
    rows = [SCENE | {"a": cut}, SCENE]
    assert brainstorm.assemble_ideas(json.dumps({"ideas": rows}), root) == [tuple(IDEA)]


@pytest.mark.parametrize("reply", [
    openai_reply() | {"status": "incomplete"},
    openai_reply() | {"error": {"message": "never-print-me"}},
    openai_reply(status="incomplete"),
    openai_reply(content=[{"type": "refusal", "refusal": "never-print-me"}]),
    openai_reply(content=[{"type": "output_text", "text": "never-print-me"}]),
    openai_reply(content=[{"type": "output_text", "text": '[["A test. Run or wait?", "wait", "run"]]'}]),
    openai_reply() | {"output": openai_reply()["output"] + [{"type": "function_call"}]},
    openai_reply() | {"output": openai_reply()["output"] * 2},
    b"never-print-me",
    b" " * 65537,
    TimeoutError("never-print-me"),
])
def test_invalid_openai_response_never_saves_retries_or_leaks(root, api, capsys, reply):
    connect, connection, response = api
    if isinstance(reply, Exception):
        response.read.side_effect = reply
    else:
        response.read.return_value = reply if isinstance(reply, bytes) else json.dumps(reply).encode()
    assert brainstorm.main(["--out", "batch.json"]) == 1
    assert not (root / "batch.json").exists()
    connect.assert_called_once()
    connection.request.assert_called_once()
    connection.close.assert_called_once()
    logs = str(capsys.readouterr())
    assert "never-print-me" not in logs and IDEA[0] not in logs


@pytest.mark.parametrize("status", [302, 401, 429, 503])
def test_openai_errors_are_not_followed_or_retried(root, api, status, capsys):
    connect, connection, response = api
    response.status = status
    assert brainstorm.main(["--out", "batch.json"]) == 1
    assert not (root / "batch.json").exists()
    connect.assert_called_once()
    connection.request.assert_called_once()
    response.read.assert_not_called()
    logs = capsys.readouterr()
    assert str(status) in logs.err and "never-print-me" not in str(logs)


def fake_client(text, *, reason="end_turn", kind="text"):
    calls = []

    def create(**kwargs):
        calls.append(kwargs)
        if isinstance(text, Exception):
            raise text
        return SimpleNamespace(stop_reason=reason, content=[SimpleNamespace(type=kind, text=text)])

    return SimpleNamespace(messages=SimpleNamespace(create=create), calls=calls)


def test_draft_is_one_review_only_batch(root, monkeypatch, capsys):
    original = (root / "questions.json").read_bytes()
    client = fake_client(json.dumps([IDEA]))
    settings = {}

    def connect(**kwargs):
        settings.update(kwargs)
        return client

    monkeypatch.setitem(sys.modules, "anthropic", SimpleNamespace(Anthropic=connect))
    out = root / "drafts" / "ideas.json"
    assert brainstorm.main(["--out", str(out)]) == 0
    assert settings == {"timeout": 45.0, "max_retries": 0}
    request, = client.calls
    assert set(request) == {"model", "system", "messages", "max_tokens"}
    assert request["model"] == brainstorm.DEFAULT_MODEL and request["max_tokens"] <= 1024
    assert "never-print-me" not in repr(request) and "Flat-white" not in repr(request)
    assert candidates("", "", "", out.read_text(encoding="utf-8")) == [tuple(IDEA)]
    assert (root / "questions.json").read_bytes() == original
    assert brainstorm.main(["--out", str(out)]) == 2
    assert len(client.calls) == 1
    assert "never-print-me" not in str(capsys.readouterr())


def test_model_override_and_normalized_pairs(root, monkeypatch):
    monkeypatch.setenv("DRO_IDEA_MODEL", "test-model")
    client = fake_client(json.dumps([
        ["A lunch break. Tea or flat white?", "tea", "flat white"],
        ["The cafe opens. Toast or cake?", "toast", "cake"],
        ["A fly needs a break. Stand or sit?", "stand", "sit"],
        ["You hear music. Hum or whistle?", "hum", "whistle"],
        IDEA,
    ]))
    assert brainstorm.brainstorm(client, root) == [tuple(IDEA)]
    assert client.calls[0]["model"] == "test-model"
    reversed_pair = ["Your friend needs help. Lend wings or share a cab?", "lend wings", "share a cab"]
    assert brainstorm.review_batch(json.dumps([IDEA, reversed_pair]), root) == [tuple(IDEA)]


@pytest.mark.parametrize("bad", [
    [], [IDEA] * 6, {"message": "a prompt"}, [["A day out?", "go"]],
    [["The cafe opens. Toast or cake?", "toast", "cake"]],
    [IDEA, ["Your train stops. Walk or wait?", "wait", "walk"]],
    [["The board meets. Tie break or tie-break?", "tie break", "tie-break"]],
    [["The president arrives. Clap or hide?", "clap", "hide"]],
    [["A visitor named Jane arrives. Sing or dance?", "sing", "dance"]],
    [["You find example.com. Read or click?", "read", "click"]],
    [["A surprise. Visit <me> or stay?", "visit <me>", "stay"]],
    [["Your team meets. Shout or whisper?", "shout\n", "whisper"]],
    [["Your turn. Write a new song or dance?", "write a new song", "dance"]],
])
def test_reject_invalid_or_empty_batches(root, bad):
    with pytest.raises(ValueError):
        brainstorm.review_batch(json.dumps(bad), root)


@pytest.mark.parametrize("reply,reason,kind", [
    (json.dumps([IDEA]), "max_tokens", "text"),
    (json.dumps([IDEA]), "refusal", "text"),
    (json.dumps([IDEA]), "end_turn", "tool_use"),
    ("never-print-me", "end_turn", "text"),
    (RuntimeError("never-print-me"), "end_turn", "text"),
])
def test_reject_incomplete_or_failed_responses_without_logging(root, monkeypatch, capsys, reply, reason, kind):
    client = fake_client(reply, reason=reason, kind=kind)
    monkeypatch.setitem(sys.modules, "anthropic", SimpleNamespace(Anthropic=lambda **kwargs: client))
    assert brainstorm.main(["--out", "batch.json"]) == 1
    assert not (root / "batch.json").exists()
    assert "never-print-me" not in str(capsys.readouterr())


def test_no_key_or_unsafe_destination_stops_before_client(root, monkeypatch):
    monkeypatch.setitem(sys.modules, "anthropic", SimpleNamespace(Anthropic=lambda **kwargs: pytest.fail("SDK")))
    for out in ("questions.json", "prompts/ideas.json", "runs/2026-12-13.json"):
        assert brainstorm.main(["--out", out]) == 2
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    assert brainstorm.main(["--out", "batch.json"]) == 2
    assert not (root / "batch.json").exists()
