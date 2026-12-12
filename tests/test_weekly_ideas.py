import json
import subprocess
import sys
from pathlib import Path

import pytest

from dro import weekly_ideas as weekly
from dro.question_text import candidates


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", "never-print-me")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", "review.md")
    monkeypatch.setenv("DRO_BATCHES", "10")
    (tmp_path / "questions.json").write_text("[]", encoding="utf-8")
    return tmp_path


def test_job_uses_standard_library_only():
    subprocess.run([sys.executable, "-S", "-c", "import dro.weekly_ideas"],
                   cwd=Path(__file__).resolve().parents[1], check=True)


@pytest.mark.parametrize("count", ["0", "11", "-1", "3.14", "ten", ""])
def test_out_of_bounds_no_calls(count, workspace, monkeypatch):
    monkeypatch.setenv("DRO_BATCHES", count)
    monkeypatch.setattr(weekly, "openai_ideas", lambda *a, **k: pytest.fail("unexpected request"))
    assert weekly.main() == 1
    assert not (workspace / "drafts").exists()


def test_missing_key_no_calls(workspace, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY")
    monkeypatch.setattr(weekly, "openai_ideas", lambda *a, **k: pytest.fail("unexpected request"))
    assert weekly.main() == 2


def test_50_themes_validate_in_five_pair_batches(workspace, monkeypatch, capsys):
    subjects = []

    def generate(key, root, *, themes):
        assert len(themes) == 5
        subjects.extend(themes)
        return [(f"A party. Mingle or pick {i}?", "mingle", f"pick {i}")
                for i in range(len(subjects) - 5, len(subjects))]

    monkeypatch.setattr(weekly, "openai_ideas", generate)
    assert weekly.main() == 0
    assert len(set(subjects)) == len(subjects) == 50
    report = (workspace / "review.md").read_text(encoding="utf-8")
    assert "50 new Dro drafts" in report and "never-print-me" not in report + str(capsys.readouterr())
    batches = sorted((workspace / "drafts/openai").glob("*.json"))
    assert len(batches) == 10
    for path in batches:
        text = path.read_text(encoding="utf-8")
        assert text in report and len(candidates("", "", "", text)) == 5
    assert (workspace / "questions.json").read_bytes() == b"[]"


def test_duplicates_across_calls_and_rejected_batches(workspace, monkeypatch):
    monkeypatch.setenv("DRO_BATCHES", "3")
    idea = ("A party. Dance or sing?", "dance", "sing")
    answers = iter([None, [idea], [
        ("A different party. Sing or dance?", "sing", "dance"),
        (idea[0], "tea", "cake"),
    ]])

    def generate(*args, **kwargs):
        result = next(answers)
        if result is None:
            raise weekly.RejectedBatch("never-print-me")
        return result

    monkeypatch.setattr(weekly, "openai_ideas", generate)
    assert weekly.main() == 0
    assert json.loads((workspace / "drafts/openai/batch-01.json").read_text()) == [list(idea)]
    assert "never-print-me" not in (workspace / "review.md").read_text()


def test_first_network_error_stops_all_requests(workspace, monkeypatch, capsys):
    calls = []

    def generate(*args, **kwargs):
        calls.append(True)
        raise TimeoutError("never-print-me")

    monkeypatch.setattr(weekly, "openai_ideas", generate)
    assert weekly.main() == 1
    assert len(calls) == 1 and "never-print-me" not in str(capsys.readouterr())
    assert not (workspace / "drafts").exists()
    assert not (workspace / "review.md").exists()
