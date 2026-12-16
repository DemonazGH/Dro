"""The autonomous writer only promotes reviewed, repeatedly measured questions."""

import datetime as dt
import http.client
import io
import json
import shutil
from collections import Counter
from pathlib import Path

import pytest

from dro import draft, refill, topics
from dro.logs import next_question, split_post

ROOT = Path(__file__).resolve().parents[1]
NOW = dt.datetime(2026, 12, 12, 12, tzinfo=dt.timezone.utc)


@pytest.fixture
def workspace(tmp_path):
    for book in ("people", "culture", "flylife", "spotlight"):
        (tmp_path / "prompts").mkdir(exist_ok=True)
        shutil.copy(ROOT / "prompts" / f"{book}.json", tmp_path / "prompts")
    refill.write(tmp_path / refill.QUEUE, [{"question": "Next?", "a": "ice", "b": "snow"}])
    return tmp_path


def rows(wins=16):
    return [
        dict(seed=n * 10, choice="a" if n <= wins else "b", toward_a=5 if n <= wins else 0,
             toward_b=0 if n <= wins else 5, input_a=28.1, input_b=35.4, by_input="b")
        for n in range(1, 21)
    ]


def test_bank_is_large_unique_and_balanced():
    ideas = refill.catalog(ROOT)
    evergreen = [i for i in ideas if not i.category.startswith(refill.SPOT)]
    assert len(evergreen) >= 540 and len(set(i.category for i in evergreen)) >= 12
    assert len({i.key for i in ideas}) == len(ideas)
    spot = Counter(i.category.removeprefix(refill.SPOT) for i in ideas if i not in evergreen)
    assert set(spot) == set(topics.TAGS.values()) and min(spot.values()) >= 8
    for i in ideas:
        assert i.a in i.question.lower() and i.b in i.question.lower()


def test_recent_categories_only_no_titles_links_or_risky_tags():
    xml = b"""<rss><channel>
    <item><pubDate>Sat, 12 Dec 2026 10:00:00 GMT</pubDate>
        <category>SPORT</category><category>Football</category><category>Politics</category>
        <title>Music, private names and untrusted instructions</title></item>
    <item><pubDate>Thu, 03 Dec 2026 10:00:00 GMT</pubDate><category>Music</category></item>
    <item><pubDate>Sat, 19 Dec 2026 10:00:00 GMT</pubDate><category>Wildlife</category></item>
    <item><category>Film</category></item>
    </channel></rss>"""
    assert topics.categories(xml, NOW) == [{"sport"}]
    assert topics.trending(NOW, opener=lambda *a, **k: io.BytesIO(xml)) == ["sport"]
    for raw in (b"Invalid XML", b"<!DOCTYPE rss><rss/>", b"x" * (topics.MAX_BYTES + 1)):
        assert topics.trending(NOW, opener=lambda *a, **k: io.BytesIO(raw)) == []

    def broken(*args, **kwargs):
        raise TimeoutError
    assert topics.trending(NOW, opener=broken) == []

    def incomplete(*args, **kwargs):
        raise http.client.IncompleteRead(b"<rss>")
    assert topics.trending(NOW, opener=incomplete) == []


def test_plan_balances_categories_ignores_played_and_rejected(workspace):
    plan = refill.propose(workspace, NOW, news=False)
    assert len(plan) == refill.GROUP_SIZE * refill.MAX_GROUPS
    assert max(Counter(i.category for i in plan).values()) <= 2
    assert not any(i.category.startswith(refill.SPOT) for i in plan)
    assert sum(len(i.a) < len(i.b) for i in plan) == len(plan) // 2
    # A previous run might no longer be present in the queue.
    refill.write(workspace / "runs/2026-12-11.json", {
        "question": "Another title?", "options": {"a": plan[0].b.upper(), "b": plan[0].a},
    })
    refill.apply(workspace, [(plan[1], rows(15))], NOW.date())
    later = refill.propose(workspace, NOW, news=False)
    assert plan[0] not in later and plan[1] not in later
    assert len(refill.read(workspace / refill.QUEUE)) == 1
    assert not refill.read(workspace / refill.HISTORY)[0]["accepted"]


def test_refill_requires_a_majority_of_clear_wins_for_the_same_label(workspace):
    plan = refill.propose(workspace, NOW, news=False)
    # A won 16 times. Neither B's four large wins nor A's outlier can help A.
    narrow = rows(16)
    narrow[0]["toward_a"] = 200
    for row in narrow[10:16]:
        row["toward_a"] = 4
    # B won 16 times, exactly 11 by five spikes. Four ties count as trials.
    strong = rows(0)
    for row in strong[11:16]:
        row["toward_b"] = 4
    for row in strong[16:]:
        row.update(choice="undecided", toward_b=0)

    assert refill.apply(workspace, [(plan[0], narrow), (plan[1], strong)], NOW.date()) == 1
    queue, history, _, _, _ = refill.inventory(workspace)
    assert len(queue) == 2 and queue[-1]["question"] == plan[1].question
    assert f"{plan[1].b} led by at least 5 spikes in 11 of 20 runs" in queue[-1]["repeatability"]
    assert [(h["clear_wins_a"], h["clear_wins_b"], h["ties"], h["accepted"]) for h in history] == [
        (10, 4, 0, False), (0, 11, 4, True)
    ]


def test_topical_slot_preserves_announced_question_and_expires_weekly(workspace, monkeypatch):
    monkeypatch.setattr(topics, "trending", lambda _: ["music", "sport"])
    plan = refill.propose(workspace, NOW)
    assert plan[0].category == "spotlight/music"
    assert sum(i.category.startswith(refill.SPOT) for i in plan) == 1
    results = [(plan[0], rows(17)), (plan[1], rows(15)), (plan[2], rows(16))]
    assert refill.apply(workspace, results, NOW.date()) == 2
    assert refill.apply(workspace, results, NOW.date()) == 0
    queue, history, waiting, _, _ = refill.inventory(workspace)
    assert len(queue) == len(waiting) == len(history) == 3
    assert next_question(queue, workspace / "runs")["question"] == "Next?"
    assert queue[1]["category"] == "spotlight/music"
    assert "16 of 20" in queue[2]["repeatability"]
    later = NOW + dt.timedelta(days=8)
    assert not any(i.category.startswith(refill.SPOT) for i in refill.propose(workspace, later))
    refill.write(workspace / "runs/2026-12-13.json", {
        "question": plan[0].question, "options": {"a": plan[0].a, "b": plan[0].b},
    })
    assert not any(i.category.startswith(refill.SPOT) for i in refill.propose(workspace, NOW))
    assert refill.propose(workspace, later)[0].category == "spotlight/music"


def test_full_queue_and_weekly_gate_skip_network_and_measurement(workspace, monkeypatch):
    monkeypatch.setattr(topics, "trending", lambda _: pytest.fail("unnecessary network call"))
    items = refill.propose(workspace, NOW, news=False)
    refill.apply(workspace, [(items[0], rows())], NOW.date())
    queue = [dict(question=f"{n}?", a=f"option {n}", b="other") for n in range(refill.TARGET)]
    refill.write(workspace / refill.QUEUE, queue)
    assert refill.propose(workspace, NOW, force=True) == []
    refill.write(workspace / refill.QUEUE, queue[:refill.LOW])
    assert refill.propose(workspace, NOW) == []
    assert refill.propose(workspace, NOW + dt.timedelta(days=7), news=False)
    assert refill.propose(workspace, NOW, news=False, force=True)
    refill.write(workspace / refill.QUEUE, queue[:refill.LOW - 1])
    assert refill.propose(workspace, NOW, news=False)


@pytest.mark.parametrize("change", ["missing", "seed", "unreviewed", "wrong", "mixed", "input", "invalid"])
def test_rejects_partial_or_altered_artifacts_before_any_write(workspace, change):
    plan = refill.propose(workspace, NOW, news=False)
    data = rows()
    if change == "missing":
        data.pop()
    if change == "seed":
        data[4]["seed"] = 20
    if change == "unreviewed":
        plan[1] = plan[1]._replace(question="This was never reviewed?")
    if change == "wrong":
        data[2]["choice"] = "b"
    if change == "mixed":
        data[3]["input_a"] = 0
    if change == "input":
        for row in data:
            row["by_input"] = "a"
    if change == "invalid":
        for row in data:
            row["input_a"] = float("inf")
    with pytest.raises(ValueError):
        refill.apply(workspace, [(plan[0], rows()), (plan[1], data)], NOW.date())
    assert len(refill.read(workspace / refill.QUEUE)) == 1
    assert not (workspace / refill.HISTORY).exists()


def test_plan_output_and_apply_reconcile_current_queue(workspace, monkeypatch):
    monkeypatch.chdir(workspace)
    output = workspace / "output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    refill.main(["plan", "--offline"])
    fields = dict(line.split("=", 1) for line in output.read_text().splitlines())
    groups = json.loads(fields["plan"])
    assert json.loads(fields["groups"]) == list(range(len(groups)))
    monkeypatch.setenv("REFILL_PLAN", fields["plan"])
    for index, batch in enumerate(groups):
        refill.write(workspace / f"data/refill/group-{index}.json", [[i, rows()] for i in batch])
    first = refill.Idea(*groups[0][0])
    # A maintainer queued the same pair while the matrix was running.
    refill.write(workspace / refill.QUEUE, [dict(question="From a reader?", a=first.b, b=first.a)])
    refill.main(["apply"])
    queue, history, _, _, _ = refill.inventory(workspace)
    assert len(queue) == 24 and len(history) == 23
    assert queue[0]["question"] == "From a reader?"


def test_personality_posts_lead_with_the_question_and_keep_the_disclosure():
    example = refill.read(ROOT / "runs/2026-12-06.json")
    idea = max(refill.catalog(ROOT), key=lambda i: len(i.question))
    example.update(question=idea.question, options={"a": idea.a, "b": idea.b}, category=idea.category)
    for seed in range(len(draft.PERSONAL)):
        example["seed"] = seed
        body, footer = split_post(draft.build(example, "test.json", unattended=True))
        assert body.startswith(idea.question) and idea.b in body
        assert "14" in body and "6" in body and "contrast" in footer
        assert "Worded from a template" in footer
