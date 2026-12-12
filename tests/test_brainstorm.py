"""Offline tests of the opt-in idea generator. No SDK or credentials required."""

import json
import sys
from types import SimpleNamespace

import pytest

from dro import brainstorm
from dro.add_questions import candidates


IDEA = ["A moth needs a lift. Share a cab or lend wings?", "share a cab", "lend wings"]


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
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
