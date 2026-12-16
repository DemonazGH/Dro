"""Tests that run on a tiny hand-made network, without the real connectome."""

import io
import json
import shutil
import urllib.error
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image
from scipy import sparse

from dro.decide import decide, input_by_option, main, make_seed, next_question, save_raster
from dro.draft import NOTES_MARKER, acceptable, build, facts, footer, insight, latest_log, post_text
from dro.draft import main as draft_main
from dro.gate import MARKER, azure_context, azure_head, changed_lines, comment, current_head, fetch_patches
from dro.gate import look, post_azure_thread, post_comment, spike_strip
from dro.gate import main as gate_main
from dro.gate import make_seed as gate_seed
from dro.graph import Graph
from dro.paths import cells, drive, path_strength
from dro import portrait_bot, telegram
from dro.portrait import load_square
from dro.portrait import make as make_portrait
from dro.publish import main as publish_main
from dro.publish import hint, multipart, send_telegram
from dro.repeat import add_to_queue, note, repeats, summary
from dro.repeat import run as repeat_run
from dro.sanity import sugar_neurons, verdict
from dro.sim import simulate
from dro.site import build as build_site
from dro.stimulus import CANVAS, local_contrast, render, render_lines, views


def chain(weight: float) -> sparse.csr_matrix:
    """Neuron 0 -> neuron 1, with the given signed synapse count."""
    return sparse.csr_matrix(([weight], ([0], [1])), shape=(2, 2), dtype=np.float32)


def test_excitation_spreads_and_inhibition_does_not():
    rates = np.array([200.0, 0.0])
    excited = simulate(chain(200.0), rates, 300.0, seed=1)
    inhibited = simulate(chain(-200.0), rates, 300.0, seed=1)
    assert excited.spike_counts[0] > 0
    assert excited.spike_counts[1] > 0
    assert inhibited.spike_counts[1] == 0


def test_silent_without_input():
    result = simulate(chain(200.0), np.zeros(2), 100.0, seed=1)
    assert result.spike_counts.sum() == 0


def test_same_seed_same_spikes():
    rates = np.array([150.0, 0.0])
    first = simulate(chain(50.0), rates, 200.0, seed=7)
    second = simulate(chain(50.0), rates, 200.0, seed=7)
    assert np.array_equal(first.spike_neurons, second.spike_neurons)
    assert np.array_equal(first.spike_times_ms, second.spike_times_ms)


def test_input_neuron_fires_once_per_input_spike():
    """Input goes straight to the voltage and input neurons are never refractory."""
    alone = sparse.csr_matrix((1, 1), dtype=np.float32)
    result = simulate(alone, np.array([600.0]), 1000.0, seed=1)
    # Well above the 455 Hz ceiling a 2.2 ms refractory period would impose.
    assert 480 < result.spike_counts[0] <= 650


def test_a_spike_clears_the_synaptic_drive():
    """One very strong input spike makes the target fire once, not in a burst."""
    rates = np.array([5.0, 0.0])
    result = simulate(chain(2000.0), rates, 2000.0, seed=1)
    sent, received = result.spike_counts
    assert sent > 0
    assert sent - 1 <= received <= sent


def test_sanity_verdict():
    good = [
        {"rate_hz": 50.0, "seed": 1, "mn9_hz": 0.0, "active": 90, "spikes": 3000},
        {"rate_hz": 200.0, "seed": 1, "mn9_hz": 60.0, "active": 250, "spikes": 14000},
    ]
    assert verdict(good, max_active=1000) == (True, [])
    runaway = [dict(good[0]), {**good[1], "active": 6000}]
    assert not verdict(runaway, max_active=1000)[0]
    falling = [{**good[0], "mn9_hz": 80.0}, dict(good[1])]
    assert not verdict(falling, max_active=1000)[0]
    silent = [dict(good[0]), {**good[1], "mn9_hz": 0.0}]
    assert not verdict(silent, max_active=1000)[0]


def test_sugar_neurons_are_picked_by_type_and_side():
    meta = pd.DataFrame(
        {
            "type": ["LB3a", "LB3d", "LB1c", "MN9", None],
            "instance": ["LB3a_R", "LB3d_L", "LB1c_R", "MN9_R", None],
        }
    )
    graph = Graph(weights=sparse.csr_matrix((5, 5), dtype=np.float32), meta=meta, info={})
    assert sugar_neurons(graph, "R").tolist() == [0]
    assert sugar_neurons(graph, "L").tolist() == [1]


def test_seed_depends_on_date_and_question():
    assert make_seed("2026-11-12", "q", "a", "b") == make_seed("2026-11-12", "q", "a", "b")
    assert make_seed("2026-11-12", "q", "a", "b") != make_seed("2026-11-13", "q", "a", "b")


def test_render_text_is_dark_on_bright():
    picture = render("yes")
    assert picture.shape == (CANVAS, CANVAS)
    assert 0.5 < picture.mean() < 1.0
    assert picture.min() < 0.5


def eye_graph() -> Graph:
    """Per side: a 6 x 6 patch of eye columns -> one LC10a cell -> DNa02."""
    rows = []
    for side in ("L", "R"):
        for hex1 in range(6):
            for hex2 in range(6):
                rows.append(("Tm1", side, "ol_intrinsic", float(hex1), float(hex2)))
        rows.append(("LC10a", side, "visual_projection", np.nan, np.nan))
        rows.append(("DNa02", side, "descending_neuron", np.nan, np.nan))
    meta = pd.DataFrame(rows, columns=["type", "somaSide", "superclass", "hex1", "hex2"])
    meta["bodyId"] = np.arange(len(meta)) + 1
    pre, post, synapses = [], [], []
    for start in (0, 38):
        pre += list(range(start, start + 36)) + [start + 36]
        post += [start + 36] * 36 + [start + 37]
        synapses += [10.0] * 36 + [400.0]
    weights = sparse.csr_matrix((synapses, (pre, post)), shape=(76, 76), dtype=np.float32)
    return Graph(weights=weights, meta=meta, info={"release": "toy"})


def test_view_comes_from_the_wiring():
    eye = views(eye_graph())
    assert eye["L"].cells.tolist() == [36] and eye["R"].cells.tolist() == [74]
    assert eye["L"].weights.shape == (36, 1)
    assert np.isclose(eye["L"].weights.sum(), 1.0)


def test_local_contrast_ignores_uniform_pictures():
    eye = views(eye_graph())["L"]
    bright = np.ones((CANVAS, CANVAS), dtype=np.float32)
    dark = np.zeros((CANVAS, CANVAS), dtype=np.float32)
    split = bright.copy()
    split[:, : CANVAS // 2] = 0.0
    assert local_contrast(bright, eye)[0] == 0.0
    assert local_contrast(dark, eye)[0] == 0.0
    assert local_contrast(split, eye)[0] > 0.9


def test_decide_on_toy_graph():
    """A picture with contrast reaches the steering neuron of its own side."""
    record, results = decide(eye_graph(), "q", "yes", "no", seed=3, duration_ms=200.0)
    assert record["choice"] in {"a", "b", "undecided"}
    assert len(record["trials"]) == 2 and len(results) == 2
    assert sum(record["steering_spikes_toward"].values()) > 0
    assert record["steering_types"] == ["DNa02"]
    assert record["trials"][0]["input_rate_hz_left"] > 0
    assert record["choice_by_input_alone"] in {"a", "b", "tie"}
    assert set(record["input_rate_hz"]) == {"a", "b"}


def relay_graph() -> Graph:
    """Eye cell 0 -> relay 1 -> right steering neuron 2. Neuron 3 inhibits the relay."""
    meta = pd.DataFrame(
        {
            "bodyId": [1, 2, 3, 4, 5],
            "type": ["LC10a", "AOTU025", "DNa02", "LT51", "DNa02"],
            "somaSide": ["R", "R", "R", "R", "L"],
            "superclass": ["visual_projection", "cb_intrinsic", "descending_neuron",
                           "visual_projection", "descending_neuron"],
        }
    )
    weights = sparse.csr_matrix(
        ([300.0, 400.0, -100.0], ([0, 1, 3], [1, 2, 1])), shape=(5, 5), dtype=np.float32
    )
    return Graph(weights=weights, meta=meta, info={})


def test_path_strength_multiplies_input_shares():
    graph = relay_graph()
    one_step, two_steps = path_strength(graph, cells(graph, ["DNa02"], "R"), steps=2)
    assert one_step[1] == 1.0  # the relay supplies all of the target's input
    assert one_step[0] == 0.0
    assert two_steps[0] == 0.75  # 300 of the relay's 400 input synapses
    assert two_steps[3] == 0.0  # inhibitory connections are not followed


def test_drive_reaches_the_steering_neuron_on_the_same_side():
    row = drive(relay_graph(), ["LC10a"], "R", rate_hz=200.0, duration_ms=500.0)
    assert row["cells_driven"] == 1
    assert row["DNa02_R"] > 0
    assert row["DNa02_L"] == 0


def test_repeat_counts_winners():
    rows = repeat_run(eye_graph(), "yes", "no", runs=2)
    assert [row["seed"] for row in rows] == [10, 20]
    counted = summary(
        [
            {"choice": "a", "toward_a": 9, "toward_b": 3},
            {"choice": "a", "toward_a": 7, "toward_b": 5},
            {"choice": "b", "toward_a": 2, "toward_b": 4},
            {"choice": "undecided", "toward_a": 2, "toward_b": 2},
        ]
    )
    assert (counted["a"], counted["b"], counted["undecided"]) == (2, 1, 1)
    assert (counted["clear_wins_a"], counted["clear_wins_b"]) == (1, 0)
    assert counted["same_winner_share"] == 0.5
    assert counted["mean_toward_a"] == 5.0


def test_cli_writes_a_log_and_passes_on_the_repeatability_note(tmp_path):
    graph = eye_graph()
    compiled = tmp_path / "compiled"
    compiled.mkdir()
    sparse.save_npz(compiled / "graph.npz", graph.weights)
    graph.meta.to_csv(compiled / "neurons.csv", index=False)
    (compiled / "info.json").write_text(json.dumps(graph.info))
    question = tmp_path / "question.json"
    question.write_text(
        json.dumps({"question": "q", "a": "yes", "b": "no", "repeatability": "measured: 20 of 20"})
    )
    arguments = ["--question", str(question), "--graph", str(compiled), "--runs", str(tmp_path / "runs")]
    arguments += ["--date", "2026-01-01", "--duration-ms", "100", "--no-raster"]
    assert main(arguments) == 0
    log = json.loads((tmp_path / "runs" / "2026-01-01.json").read_text())
    assert log["repeatability"] == "measured: 20 of 20"
    assert log["options"] == {"a": "yes", "b": "no"}
    assert main(arguments) == 0  # a second run on the same date gets its own file
    assert (tmp_path / "runs" / "2026-01-01-2.json").exists()


def test_input_by_option_follows_the_swap_of_sides():
    trials = [
        {"left_eye": "a", "right_eye": "b", "input_rate_hz_left": 40.0, "input_rate_hz_right": 30.0},
        {"left_eye": "b", "right_eye": "a", "input_rate_hz_left": 32.0, "input_rate_hz_right": 44.0},
    ]
    assert input_by_option(trials) == ({"a": 42.0, "b": 31.0}, "a")
    trials[1]["input_rate_hz_right"] = 22.0
    assert input_by_option(trials) == ({"a": 31.0, "b": 31.0}, "tie")


def run_log(choice="a", toward=(33, 0), rates=(41.8, 34.2), note="measured: 20 of 20", steering=None):
    """A run log with only the fields a draft needs.

    ``steering`` gives the left and right steering spikes of the two trials.
    """
    log = {
        "date": "2026-11-12",
        "question": "Tabs or spaces?",
        "options": {"a": "tabs", "b": "spaces"},
        "choice": choice,
        "steering_spikes_toward": {"a": toward[0], "b": toward[1]},
        "seed": 7,
        "trials": [
            {"left_eye": "a", "right_eye": "b",
             "input_rate_hz_left": rates[0], "input_rate_hz_right": rates[1]},
            {"left_eye": "b", "right_eye": "a",
             "input_rate_hz_left": rates[1], "input_rate_hz_right": rates[0]},
        ],
    }
    if note:
        log["repeatability"] = note
    if steering:
        for trial, (left, right) in zip(log["trials"], steering):
            trial.update(steering_spikes_left=left, steering_spikes_right=right, neurons_active=350)
        log["graph"] = {"neurons": 165122}
        log["input"] = {"cells_left": 135, "cells_right": 140}
    return log


def test_draft_states_the_decision_and_keeps_the_footer():
    draft = build(run_log(), "2026-11-12.json")
    post, rest = draft.split("\n\nDecided by the fly:", 1)
    assert "tabs" in post and "33" in post
    assert 'Decided by the fly: "tabs", 33 steering spikes against 0.' in draft
    assert "today it did." in draft
    assert "Worded from a template, edited by the human." in draft
    assert "It is not alive" in draft
    assert NOTES_MARKER in rest
    assert "Choice by input alone: a; choice of the pipeline: a" in draft


def test_one_spike_is_not_called_spikes():
    from dro.draft import DECIDED, PERSONAL, UNDECIDED, template_post
    from dro.logs import split_post

    for seed in range(len(DECIDED) * len(PERSONAL)):
        for category in (None, "instinct"):
            log = dict(run_log(toward=(1, 0)), seed=seed)
            if category:
                log["category"] = category
            draft = build(log, "2026-12-16.json", unattended=True)
            assert "1 spikes" not in draft and "1 steering spikes" not in draft and "1 times" not in draft
            assert 'Decided by the fly: "tabs", 1 steering spike against 0.' in draft
            split_post(draft)  # the published part still carries the whole disclosure
    for seed in range(len(UNDECIDED)):
        tie = facts(dict(run_log(choice="undecided", toward=(1, 1)), seed=seed))
        assert "1 spikes" not in template_post(tie) and "1 times" not in template_post(tie)
    assert "fired once for each option" in footer(tie, worded_by_model=False)
    assert "33 steering spikes against 0." in build(run_log(), "2026-11-12.json")


def test_footer_says_when_the_fly_went_against_the_contrast():
    known = facts(run_log(choice="b", toward=(3, 9)))
    text = footer(known, worded_by_model=False)
    assert 'Decided by the fly: "spaces", 9 steering spikes against 3.' in text
    assert 'today that was "tabs", and the fly went the other way.' in text


def test_footer_warns_about_unmeasured_pairs_and_ties():
    known = facts(run_log(choice="undecided", toward=(4, 4), rates=(30.0, 30.0), note=None))
    text = footer(known, worded_by_model=True)
    assert "Decided by the fly: nothing." in text
    assert "has not been measured for repeatability" in text
    assert "the two had the same contrast" in text
    assert "Worded by a language model, edited by the human." in text
    assert "fewer than five" not in build(run_log(toward=(33, 0)), "x.json")
    assert "fewer than five" in build(run_log(toward=(3, 1)), "x.json")


def test_language_model_gets_only_the_decision_and_never_writes_the_footer():
    class Block:
        type = "text"
        text = "  A post about tabs.  "

    class Response:
        stop_reason = "end_turn"
        content = [Block()]

    class Messages:
        def create(self, **request):
            self.request = request
            return Response()

    class Client:
        def __init__(self):
            self.beta = type("Beta", (), {"messages": Messages()})()

    client = Client()
    draft = build(run_log(), "2026-11-12.json", use_model=True, client=client)
    assert draft.startswith("A post about tabs.\n\nWhat this shows:")  # the line is added by code
    assert "Worded by a language model" in draft
    sent = json.loads(client.beta.messages.request["messages"][0]["content"])
    assert sent == {"question": "Tabs or spaces?", "decided": True, "winner": "tabs",
                    "loser": "spaces", "won": 33, "lost": 0}


def test_draft_cli_picks_the_newest_log(tmp_path):
    runs = tmp_path / "runs"
    runs.mkdir()
    for name in ("2026-11-11.json", "2026-11-12.json", "2026-11-12-2.json", "notes.json"):
        (runs / name).write_text(json.dumps(run_log()))
    assert latest_log(runs).name == "2026-11-12-2.json"
    assert draft_main(["--runs", str(runs), "--out", str(tmp_path / "drafts")]) == 0
    assert (tmp_path / "drafts" / "2026-11-12-2.md").read_text().count("Decided by the fly:") == 1


def test_next_question_takes_unasked_first_then_the_oldest(tmp_path):
    queue = [{"question": "q1", "a": "tabs", "b": "spaces"},
             {"question": "q2", "a": "yes", "b": "no"},
             {"question": "q3", "a": "cat", "b": "dog"}]
    assert next_question(queue, tmp_path)["question"] == "q1"
    (tmp_path / "2026-11-12.json").write_text(json.dumps({"options": {"a": "ship", "b": "wait"}}))
    (tmp_path / "2026-11-12-2.json").write_text(json.dumps({"options": {"a": "tabs", "b": "spaces"}}))
    assert next_question(queue, tmp_path)["question"] == "q2"
    (tmp_path / "2026-11-13.json").write_text(json.dumps({"options": {"a": "no", "b": "yes"}}))
    (tmp_path / "2026-11-14.json").write_text(json.dumps({"options": {"a": "cat", "b": "dog"}}))
    assert next_question(queue, tmp_path)["question"] == "q1"  # all asked: the oldest comes round again


def test_cli_asks_the_next_question_of_the_queue(tmp_path):
    graph = eye_graph()
    compiled = tmp_path / "compiled"
    compiled.mkdir()
    sparse.save_npz(compiled / "graph.npz", graph.weights)
    graph.meta.to_csv(compiled / "neurons.csv", index=False)
    (compiled / "info.json").write_text(json.dumps(graph.info))
    queue = tmp_path / "questions.json"
    queue.write_text(json.dumps([{"question": "q1", "a": "yes", "b": "no", "repeatability": "r1", "category": "habits"},
                                 {"question": "q2", "a": "cat", "b": "dog"}]))
    arguments = ["--queue", str(queue), "--graph", str(compiled), "--runs", str(tmp_path / "runs")]
    arguments += ["--date", "2026-01-01", "--duration-ms", "100", "--no-raster"]
    assert main(arguments) == 0 and main(arguments) == 0
    first = json.loads((tmp_path / "runs" / "2026-01-01.json").read_text())
    second = json.loads((tmp_path / "runs" / "2026-01-01-2.json").read_text())
    assert (first["question"], first["repeatability"]) == ("q1", "r1")
    assert first["category"] == "habits" and "category" not in second
    assert second["question"] == "q2" and "repeatability" not in second


def test_unattended_draft_says_nobody_edited_it():
    draft = build(run_log(), "2026-11-12.json", unattended=True)
    assert "Worded from a template. Automatic post, no human edited it." in draft
    assert "edited by the human" not in draft
    published = post_text(draft)
    assert NOTES_MARKER not in published and "Seed" not in published
    assert published.endswith("It is not alive and it cannot read.")


def test_posts_from_the_language_model_are_filtered():
    assert acceptable("Leadership is a window. I walked into it.")
    assert not acceptable("As a conscious being, I chose tabs.")
    assert not acceptable("You should invest in bananas.")
    assert not acceptable("word " * 200)


def test_repeat_note_and_queue(tmp_path):
    rows = [{"choice": "a", "toward_a": 30, "toward_b": 2, "input_a": 41.8, "input_b": 34.2,
             "by_input": "a"}] * 18
    rows += [{"choice": "b", "toward_a": 1, "toward_b": 3, "input_a": 41.8, "input_b": 34.2,
              "by_input": "a"}] * 2
    assert repeats(summary(rows))
    assert not repeats(summary(rows[:2] + rows[-2:]))
    text = note("tabs", "spaces", rows, "2026-11-12")
    assert "tabs won 18 of 20 runs" in text
    assert "tabs led by at least 5 spikes in 18 of 20 runs" in text
    assert "tabs is also the picture with more contrast (41.8 Hz of input against 34.2 Hz)" in text
    queue = tmp_path / "questions.json"
    assert not add_to_queue(queue, "Tabs or spaces?", "tabs", "spaces", rows[:18], "2026-11-12")
    assert not queue.exists()
    assert add_to_queue(queue, "Tabs or spaces?", "tabs", "spaces", rows, "2026-11-12")
    assert not add_to_queue(queue, "Spaces or tabs?", "spaces", "tabs", rows, "2026-11-12")
    assert json.loads(queue.read_text()) == [
        {"question": "Tabs or spaces?", "a": "tabs", "b": "spaces", "repeatability": text}
    ]


class FakeTelegram:
    """Stands in for urllib.request.urlopen and records what was sent."""

    def __init__(self, answer=None):
        self.requests = []
        self.answer = answer or {"ok": True}

    def __call__(self, request, timeout):
        self.requests.append(request)
        return self

    def __enter__(self):
        return self

    def __exit__(self, *unused):
        return False

    def read(self):
        return json.dumps(self.answer).encode()


def test_telegram_sends_the_picture_with_the_post_as_caption(tmp_path):
    photo = tmp_path / "2026-11-13.png"
    photo.write_bytes(b"png bytes")
    fake = FakeTelegram()
    assert send_telegram("the post", photo, "TOKEN", "@flycorp", opener=fake) == ["sendPhoto"]
    request = fake.requests[0]
    assert request.full_url == "https://api.telegram.org/botTOKEN/sendPhoto"
    assert b'name="caption"\r\n\r\nthe post' in request.data
    assert b"png bytes" in request.data
    assert request.get_header("Content-type").startswith("multipart/form-data; boundary=")


def test_telegram_sends_long_posts_as_a_separate_message(tmp_path):
    photo = tmp_path / "2026-11-13.png"
    photo.write_bytes(b"png bytes")
    fake = FakeTelegram()
    long_post = "word " * 300
    assert send_telegram(long_post, photo, "TOKEN", "1", opener=fake) == ["sendPhoto", "sendMessage"]
    assert b"caption" not in fake.requests[0].data
    assert b"reply_markup" not in fake.requests[0].data
    message = json.loads(fake.requests[1].data)
    assert message["chat_id"] == "1" and message["text"] == long_post
    assert message["reply_markup"]["inline_keyboard"][0][0]["url"].endswith("/interactive/?lang=en")
    assert send_telegram("short", None, "TOKEN", "1", opener=FakeTelegram()) == ["sendMessage"]


def test_telegram_failure_does_not_leak_the_token():
    try:
        send_telegram("x", None, "SECRET", "1", opener=FakeTelegram({"ok": False, "description": "chat not found"}))
    except RuntimeError as error:
        assert "chat not found" in str(error) and "SECRET" not in str(error)
    else:
        raise AssertionError("a refused message must raise")
    body, content_type = multipart({"chat_id": "1"}, "photo", "a.png", b"x")
    assert body.endswith(b"--\r\n") and "boundary=" in content_type


class FailingTelegram(FakeTelegram):
    """Answers with the given HTTP errors first, then accepts the call."""

    def __init__(self, *failures):
        super().__init__()
        self.failures = list(failures)

    def __call__(self, request, timeout):
        self.requests.append(request)
        if self.failures:
            code, said = self.failures.pop(0)
            raise urllib.error.HTTPError(request.full_url, code, "", None, io.BytesIO(json.dumps(said).encode()))
        return self


def test_telegram_tries_again_when_the_fault_is_on_its_side(monkeypatch):
    waits = []
    monkeypatch.setattr(telegram.time, "sleep", waits.append)
    once = FailingTelegram((500, {"ok": False, "description": "Internal Server Error"}))
    assert send_telegram("the post", None, "SECRET", "1", opener=once) == ["sendMessage"]
    assert len(once.requests) == 2 and waits == [5]

    slow_down = FailingTelegram((429, {"description": "Too Many Requests", "parameters": {"retry_after": 7}}))
    send_telegram("the post", None, "SECRET", "1", opener=slow_down)
    assert waits == [5, 7]

    waits.clear()
    down = FailingTelegram(*[(502, {})] * 9)
    try:
        send_telegram("the post", None, "SECRET", "1", opener=down)
    except telegram.TelegramError as error:
        assert error.passing and "502" in str(error) and "SECRET" not in str(error)
        assert "Telegram's side" in hint(error) and "TELEGRAM_CHAT_ID" not in hint(error)
    else:
        raise AssertionError("a fault that lasts must raise in the end")
    assert len(down.requests) == 4 and waits == [5, 20, 60]


def test_telegram_does_not_repeat_a_call_that_was_refused(monkeypatch):
    waits = []
    monkeypatch.setattr(telegram.time, "sleep", waits.append)
    refused = FailingTelegram((403, {"ok": False, "description": "Forbidden: bot is not a member of the channel"}))
    try:
        send_telegram("the post", None, "SECRET", "1", opener=refused)
    except telegram.TelegramError as error:
        assert not error.passing and "not a member" in str(error) and "SECRET" not in str(error)
        assert "TELEGRAM_CHAT_ID" in hint(error)
    else:
        raise AssertionError("a refused message must raise")
    assert len(refused.requests) == 1 and waits == []


def test_publish_picks_the_newest_post_and_stays_quiet_without_credentials(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    for name in ("2026-11-12.md", "2026-11-12-4.md", "2026-11-12-3.md"):
        (tmp_path / name).write_text(build(run_log(), name, unattended=True))
    assert publish_main(["--runs", str(tmp_path)]) == 0
    printed = capsys.readouterr().out
    assert "2026-11-12-4.md" in printed and "not switched on" in printed
    assert publish_main(["--runs", str(tmp_path / "empty")]) == 1


def test_activity_picture_is_written_for_decided_and_undecided_runs(tmp_path):
    graph = eye_graph()
    record, results = decide(graph, "q", "yes", "no", seed=3, duration_ms=200.0)
    record = {"date": "2026-01-01", **record}
    save_raster(graph, results, record, tmp_path / "decided.png")
    record.update(choice="undecided", choice_label=None, steering_spikes_toward={"a": 4, "b": 4},
                  question="You have a balcony in a new city. Would you rather overlook a quiet canal or a busy square?")
    save_raster(graph, results, record, tmp_path / "undecided.png")
    for name in ("decided.png", "undecided.png"):
        assert (tmp_path / name).stat().st_size > 10_000


PATCH = """@@ -1,4 +1,5 @@
 def area(width, height):
-    return width + height
+    # The area of a rectangle.
+    return width * height
 
+
"""


def test_changed_lines_splits_a_patch_and_skips_headers_and_blank_lines():
    added, removed = changed_lines([PATCH, "--- a/x\n+++ b/x\n@@ -1 +1 @@\n-old\n+new\n"])
    assert added == ["    # The area of a rectangle.", "    return width * height", "new"]
    assert removed == ["    return width + height", "old"]


def test_changed_lines_keeps_code_that_starts_with_plus_plus_or_minus_minus():
    patch = "@@ -1,2 +1,2 @@\n---counter;\n+++counter;\n context\n"
    assert changed_lines([patch]) == (["++counter;"], ["--counter;"])
    two_files = (
        "diff --git a/a.c b/a.c\n--- a/a.c\n+++ b/a.c\n@@ -1 +1 @@\n-x\n+y\n"
        "\\ No newline at end of file\n"
        "diff --git a/b.c b/b.c\n--- a/b.c\n+++ b/b.c\n@@ -0,0 +1 @@\n+z\n"
    )
    assert changed_lines([two_files]) == (["y", "z"], ["x"])


def test_gate_seed_is_fixed_by_the_commit():
    assert gate_seed("o/r", 7, "abc") == gate_seed("o/r", 7, "abc")
    assert gate_seed("o/r", 7, "abc") != gate_seed("o/r", 7, "abd")
    assert gate_seed("o/r", 7, "abc") != gate_seed("o/r", 8, "abc")


def test_code_is_drawn_from_the_top_left_and_cut_off():
    page = render_lines(["x = 1"] * 40)
    assert page.shape == (CANVAS, CANVAS) and page.min() < 0.5
    assert page[:, CANVAS // 2 :].min() == 1.0  # short lines leave the right half empty
    assert render_lines([]).min() == 1.0


def test_spike_strip_marks_when_the_neuron_fired():
    strip = spike_strip(np.array([0.0, 500.0, 999.0]), 1000.0, width=10)
    assert strip == "|····|···|"


def test_gate_comment_says_what_it_is_and_what_it_is_not():
    graph = eye_graph()
    record, results = look(graph, ["return width * height"] * 6, [], seed=3, title="q")
    assert record["choice"] == "a"  # only the new lines were there to turn to
    text = comment(graph, record, results, "https://example.org/run")
    assert text.startswith(MARKER + "\n### Fly Gate: LGTM. I did not read it.")
    assert "A code review. The fly cannot read" in text
    assert "not a fly and not alive" in text
    assert "left eye: the new lines, right eye: the old lines" in text
    assert "[activity picture](https://example.org/run)" in text
    assert "adds (6 in all)" in text and "removes (0 in all)" in text


class FakeGitHub:
    """Stands in for urllib.request.urlopen and answers by address."""

    def __init__(self, answers):
        self.answers, self.requests = answers, []

    def __call__(self, request, timeout):
        self.requests.append(request)
        self.current = next(body for part, body in self.answers if part in request.full_url)
        return self

    def __enter__(self):
        return self

    def __exit__(self, *unused):
        return False

    def read(self):
        return json.dumps(self.current).encode()


def test_gate_comment_is_created_once_and_updated_afterwards():
    fresh = FakeGitHub([("/issues/7/comments", [{"id": 1, "body": "someone else"}])])
    assert post_comment("https://api", "o/r", 7, "T", MARKER + " new", opener=fresh) == "created"
    assert fresh.requests[-1].get_method() == "POST"
    previous = MARKER + "\n### Fly Gate: old"
    bot = "github-actions[bot]"
    comments = [
        {"id": 3, "user": {"login": "reader"}, "body": previous},
        {"id": 4, "user": {"login": bot}, "body": "Quoting " + previous},
        {"id": 5, "user": {"login": bot}, "body": previous},
    ]
    again = FakeGitHub([("/issues/comments/5", {}), ("/issues/7/comments", comments)])
    assert post_comment("https://api", "o/r", 7, "T", MARKER + " new", opener=again, author=bot) == "updated"
    assert again.requests[-1].get_method() == "PATCH"
    assert again.requests[-1].full_url.endswith("/issues/comments/5")
    assert again.requests[-1].get_header("Authorization") == "Bearer T"


def test_gate_finds_its_comment_on_a_later_page():
    crowd = [{"id": i, "body": "chatter"} for i in range(100)]
    github = FakeGitHub([("/issues/comments/777", {}),
                         ("&page=2", [{"id": 777, "body": MARKER + "\n### Fly Gate: old"}]),
                         ("&page=1", crowd)])
    assert post_comment("https://api", "o/r", 7, "T", MARKER + " new", opener=github) == "updated"
    assert [request.get_method() for request in github.requests] == ["GET", "GET", "PATCH"]


def test_gate_asks_for_the_current_head_of_the_pull_request():
    github = FakeGitHub([("/pulls/7", {"head": {"sha": "abc"}})])
    assert current_head("https://api", "o/r", 7, "T", opener=github) == "abc"


def test_gate_reads_all_pages_of_changed_files():
    first = [{"filename": f"f{i}", "patch": "+x"} for i in range(99)] + [{"filename": "binary"}]
    github = FakeGitHub([("&page=2", [{"filename": "last", "patch": "-y"}]), ("&page=1", first)])
    patches = fetch_patches("https://api", "o/r", 7, "T", opener=github)
    assert len(patches) == 100 and patches[-1] == "-y"


def test_gate_cli_on_a_patch_file(tmp_path, monkeypatch, capsys):
    for name in ("GITHUB_TOKEN", "GITHUB_STEP_SUMMARY", "GITHUB_EVENT_PATH"):
        monkeypatch.delenv(name, raising=False)
    graph = eye_graph()
    compiled = tmp_path / "compiled"
    compiled.mkdir()
    sparse.save_npz(compiled / "graph.npz", graph.weights)
    graph.meta.to_csv(compiled / "neurons.csv", index=False)
    (compiled / "info.json").write_text(json.dumps(graph.info))
    removal = tmp_path / "removal.patch"
    removal.write_text("@@ -1,3 +0,0 @@\n-return width + height\n-return width + height\n-return 1\n")
    arguments = ["--graph", str(compiled), "--patch", str(removal), "--out", str(tmp_path / "out")]
    assert gate_main(arguments) == 0
    assert "Changes requested. I did not read it." in capsys.readouterr().out
    assert (tmp_path / "out" / "fly-gate.png").exists()
    assert json.loads((tmp_path / "out" / "fly-gate.json").read_text())["choice"] == "b"
    assert gate_main(arguments + ["--enforce"]) == 1
    empty = tmp_path / "empty.patch"
    empty.write_text("@@ -1 +1 @@\n context only\n")
    assert gate_main(["--graph", str(compiled), "--patch", str(empty), "--enforce"]) == 0
    assert "nothing to look at" in capsys.readouterr().out


AZURE = {
    "TF_BUILD": "True",
    "SYSTEM_PULLREQUEST_PULLREQUESTID": "42",
    "SYSTEM_PULLREQUEST_SOURCECOMMITID": "abc123",
    "SYSTEM_COLLECTIONURI": "https://dev.azure.com/org/",
    "SYSTEM_TEAMPROJECT": "My Project",
    "BUILD_REPOSITORY_ID": "repo-id",
    "BUILD_REPOSITORY_PROVIDER": "TfsGit",
    "BUILD_BUILDID": "900",
}


def test_azure_context_is_read_from_the_build_variables():
    assert azure_context({}) is None
    assert azure_context({"TF_BUILD": "True"}) is None  # not a pull request build
    found = azure_context(AZURE)
    assert found["number"] == 42 and found["head"] == "abc123" and found["azure_repos"]
    assert found["pull"] == (
        "https://dev.azure.com/org/My%20Project/_apis/git/repositories/repo-id/pullRequests/42"
    )
    assert found["run"] == "https://dev.azure.com/org/My%20Project/_build/results?buildId=900"
    assert not azure_context({**AZURE, "BUILD_REPOSITORY_PROVIDER": "GitHub"})["azure_repos"]


def test_azure_thread_is_created_closed_and_updated_afterwards():
    pull = azure_context(AZURE)["pull"]
    fresh = FakeGitHub([("/threads?", {"value": [{"id": 1, "comments": [{"id": 1, "content": "a review"}]}]})])
    assert post_azure_thread(pull, "T", "### Fly Gate: LGTM", opener=fresh) == "created"
    created = fresh.requests[-1]
    assert created.get_method() == "POST" and "api-version=7.0" in created.full_url
    sent = json.loads(created.data)
    assert sent["status"] == "closed" and sent["comments"][0]["content"] == "### Fly Gate: LGTM"
    assert created.get_header("Authorization") == "Bearer T"
    assert "X-github-api-version" not in created.headers

    earlier = {"value": [{"id": 9, "comments": [{"id": 3, "content": "### Fly Gate: No opinion"}]}]}
    again = FakeGitHub([("/threads/9/comments/3", {}), ("/threads?", earlier)])
    assert post_azure_thread(pull, "T", "### Fly Gate: LGTM", opener=again) == "updated"
    assert again.requests[-1].get_method() == "PATCH"
    assert json.loads(again.requests[-1].data) == {"content": "### Fly Gate: LGTM"}


def test_azure_head_and_plain_comment():
    pull = azure_context(AZURE)["pull"]
    server = FakeGitHub([("/pullRequests/42?", {"lastMergeSourceCommit": {"commitId": "abc123"}})])
    assert azure_head(pull, "T", opener=server) == "abc123"
    graph = eye_graph()
    record, results = look(graph, ["return width * height"] * 6, [], seed=3, title="q")
    text = comment(graph, record, results, "https://example.org/run", plain=True)
    assert text.startswith("### Fly Gate:") and MARKER not in text and "<sub>" not in text
    assert "A code review. The fly cannot read" in text


def test_gate_cli_in_azure_pipelines_without_a_token(tmp_path, monkeypatch, capsys):
    for name in ("GITHUB_TOKEN", "GITHUB_STEP_SUMMARY", "GITHUB_EVENT_PATH", "SYSTEM_ACCESSTOKEN"):
        monkeypatch.delenv(name, raising=False)
    for name, value in AZURE.items():
        monkeypatch.setenv(name, value)
    graph = eye_graph()
    compiled = tmp_path / "compiled"
    compiled.mkdir()
    sparse.save_npz(compiled / "graph.npz", graph.weights)
    graph.meta.to_csv(compiled / "neurons.csv", index=False)
    (compiled / "info.json").write_text(json.dumps(graph.info))
    patch = tmp_path / "pr.patch"
    patch.write_text("@@ -0,0 +1,2 @@\n+return width * height\n+return 1\n")
    out = tmp_path / "out"
    assert gate_main(["--graph", str(compiled), "--patch", str(patch), "--out", str(out)]) == 0
    printed = capsys.readouterr()
    assert "### Fly Gate: LGTM. I did not read it." in printed.out
    assert MARKER not in printed.out
    assert "##vso[task.uploadsummary]" in printed.out and (out / "fly-gate.md").exists()
    assert "comment: not posted" in printed.err
    assert "buildId=900" in printed.out
    assert gate_main(["--graph", str(compiled)]) == 2  # Azure needs the diff as a patch


def test_portrait_crops_the_photo_and_writes_a_poster(tmp_path):
    photo = tmp_path / "photo.png"
    wide = np.zeros((60, 120), dtype=np.uint8)
    wide[:, 30:60] = 255  # left half of the middle square is bright
    Image.fromarray(wide).save(photo)
    square = load_square(photo)
    assert square.shape == (CANVAS, CANVAS)
    assert square[:, : CANVAS // 2].mean() > 0.9 and square[:, CANVAS // 2 :].mean() < 0.1
    numbers = make_portrait(eye_graph(), photo, tmp_path / "portrait.png", "Test")
    assert (tmp_path / "portrait.png").stat().st_size > 10_000
    assert numbers["neurons"] == 76 and numbers["fired"] > 0
    assert make_portrait(eye_graph(), photo, tmp_path / "again.png") == numbers  # same photo, same poster


class FakeBot:
    """Stands in for the Telegram Bot API: answers by method and records the calls."""

    def __init__(self, results):
        self.results, self.calls = results, []

    def __call__(self, request, timeout):
        address = request.full_url
        if "/file/bot" in address:
            self.calls.append(("download", address.rsplit("/", 1)[-1]))
            self.body = b"photo bytes"
            return self
        method = address.rsplit("/", 1)[-1]
        sent = request.data
        try:
            sent = json.loads(sent)
        except ValueError:
            pass  # a photo upload is not JSON
        self.calls.append((method, sent))
        self.body = json.dumps({"ok": True, "result": self.results.get(method)}).encode()
        return self

    def __enter__(self):
        return self

    def __exit__(self, *unused):
        return False

    def read(self):
        return self.body


def private(update_id, sender, **content):
    return {"update_id": update_id,
            "message": {"chat": {"id": sender, "type": "private"}, "from": {"id": sender}, **content}}


def test_portrait_bot_serves_administrators_only():
    bot = FakeBot({
        "getUpdates": [
            private(10, 1, photo=[{"file_id": "small"}, {"file_id": "large"}], caption="  Grace  "),
            private(11, 2, photo=[{"file_id": "stranger"}]),
            private(12, 2, text="hello again"),
            private(13, 1, text="hello"),
            {"update_id": 14, "message": {"chat": {"id": -5, "type": "channel"}}},
        ],
        "getChatAdministrators": [{"user": {"id": 1}}, {"user": {"id": 99, "is_bot": True}}],
        "getFile": {"file_path": "photos/file_7.jpg"},
    })
    made = []

    def make(photo, out, name):
        made.append((photo.read_bytes(), name))
        out.write_bytes(b"poster")
        return {"neurons": 165122, "fired": 477}

    counts = portrait_bot.serve("TOKEN", "@channel", None, opener=bot, make=make)
    assert counts == {"portraits": 1, "refused": 2, "other": 1, "failed": 0}
    assert made == [(b"photo bytes", "Grace")]
    methods = [name for name, _ in bot.calls]
    assert methods == ["getUpdates", "getChatAdministrators", "getFile", "download", "sendPhoto",
                       "sendMessage", "sendMessage", "getUpdates"]
    assert ("getFile", {"file_id": "large"}) in bot.calls  # the largest size, and never the stranger's
    assert bot.calls[5][1] == {"chat_id": 2, "text": portrait_bot.NOT_OPEN}  # told once, not twice
    assert bot.calls[6][1] == {"chat_id": 1, "text": portrait_bot.HOW_TO}
    assert bot.calls[-1][1] == {"offset": 15, "timeout": 0}
    assert b"477 of 165,122 simulated neurons fired" in bot.calls[4][1]


def test_portrait_bot_does_nothing_without_messages_or_credentials(monkeypatch, capsys):
    quiet = FakeBot({"getUpdates": []})
    assert portrait_bot.serve("TOKEN", "@channel", None, opener=quiet)["portraits"] == 0
    assert [name for name, _ in quiet.calls] == ["getUpdates"]
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    assert portrait_bot.main(["--peek"]) == 0
    assert capsys.readouterr().out.strip() == "waiting=0"


def site_root(tmp_path):
    """A copy of what the site is built from, with three made-up runs."""
    here = Path(__file__).resolve().parent.parent
    root = tmp_path / "repo"
    shutil.copytree(here / "web", root / "web")
    (root / "docs" / "sample-portrait").mkdir(parents=True)
    shutil.copyfile(here / "docs" / "sample-portrait" / "grace.png", root / "docs" / "sample-portrait" / "grace.png")
    runs = root / "runs"
    runs.mkdir()
    first = run_log(choice="b", toward=(3, 9))
    first.update(choice_by_input_alone="a", input_rate_hz={"a": 41.8, "b": 34.2})
    (runs / "2026-11-12.json").write_text(json.dumps(first))
    second = run_log(choice="undecided", toward=(4, 4))
    second["question"] = "<script>alert(1)</script> or not?"
    (runs / "2026-11-12-2.json").write_text(json.dumps(second))
    newest = run_log()
    newest.update(choice_by_input_alone="a", input_rate_hz={"a": 41.8, "b": 34.2}, question="Newest question?")
    (runs / "2026-11-13.json").write_text(json.dumps(newest))
    (runs / "2026-11-13.md").write_text(build(newest, "2026-11-13.json", unattended=True))
    Image.new("L", (120, 74)).save(runs / "2026-11-13.png")
    Image.new("L", (120, 74)).save(runs / "2026-11-12.png")
    (root / "questions.json").write_text(json.dumps([
        {"question": "Tabs or spaces?", "a": "tabs", "b": "spaces"},
        {"question": "Cat or dog?", "a": "cat", "b": "dog"},
    ]))
    return root


def test_site_is_built_from_the_logs(tmp_path):
    root = site_root(tmp_path)
    numbers = build_site(root, tmp_path / "site")
    assert numbers == {"decisions": 3, "newest": "2026-11-13", "waiting": 1}
    page = (tmp_path / "site" / "index.html").read_text(encoding="utf-8")
    for name in ("style.css", "favicon.svg", "portrait.png", "runs/2026-11-13.png", "runs/2026-11-12.png"):
        assert (tmp_path / "site" / name).exists()
    assert page.index("Newest question?") < page.index('id="archive"')  # the newest decision leads
    assert "Dro turned towards <strong>tabs</strong>" in page
    assert "Automatic post, no human edited it." in page and NOTES_MARKER not in page
    assert page.count('fetchpriority="high"') == 1 and 'loading="lazy"' in page
    assert 'width="120" height="74"' in page  # sizes come from the pictures themselves
    assert "Next in the queue: “Cat or dog?”" in page
    assert "<span class=\"figure\">1 of 2</span>" in page  # the fly agreed with the contrast once of twice
    assert 'id="mistakes"' in page and "The first simulator left out one step" in page
    lab = (tmp_path / "site" / "what-went-wrong" / "index.html").read_text(encoding="utf-8")
    assert lab.count('<li class="card"><h3>') == 5


def test_site_escapes_logs_and_loads_only_the_local_challenge_script(tmp_path):
    root = site_root(tmp_path)
    build_site(root, tmp_path / "site")
    page = (tmp_path / "site" / "decisions" / "2026-11-12-2" / "index.html").read_text(encoding="utf-8")
    assert page.count("<script") == 1
    assert '<script src="../../challenge.js" defer></script>' in page
    assert "&lt;script&gt;alert(1)&lt;/script&gt; or not?" in page
    assert "undecided" in page


def test_insight_names_a_tie_and_a_margin_inside_the_noise():
    tie = insight(facts(run_log(choice="undecided", toward=(4, 4))))
    assert tie.startswith("What this shows: the two counts were equal")
    close = insight(facts(run_log(choice="b", toward=(13, 14))))
    assert "the margin was one spike" in close and "inside that noise" in close
    # A small margin is noise even when the fly went against the contrast.
    assert "the wiring makes the call" not in close
    assert "the margin was 4 spikes" in insight(facts(run_log(toward=(9, 5))))


def test_insight_says_when_the_wiring_overruled_the_contrast():
    line = insight(facts(run_log(choice="b", toward=(3, 19))))  # "tabs" has more contrast
    assert 'the picture with more contrast was "tabs", yet the brain turned to "spaces"' in line
    assert "4 of 34 pairs" in line


def test_insight_is_true_of_the_run_and_fixed_by_the_seed():
    # Trial 1 shows a on the left, trial 2 on the right.
    right_only = run_log(toward=(20, 0), steering=[(0, 9), (0, 20)])
    followed = run_log(toward=(40, 6), steering=[(18, 2), (4, 22)])
    seen = set()
    for seed in range(12):
        right_only["seed"] = followed["seed"] = seed
        first, second = insight(facts(right_only)), insight(facts(followed))
        assert first == insight(facts(right_only))  # the same run always gets the same line
        assert "the turn followed the picture" not in first  # the right side won both times
        assert "only the" not in second  # both sides fired
        seen.update((first, second))
    assert any("only the right steering neuron fired" in line for line in seen)
    assert any('the turn followed the picture. "tabs" won' in line for line in seen)
    assert any("350 of 165,122 simulated neurons fired" in line for line in seen)
    assert any("through 275 cells" in line for line in seen)
    assert any("the fly cannot read" in line for line in seen)
    # A log without trial details still gets a true line.
    assert insight(facts(run_log())).startswith("What this shows: the fly cannot read")
