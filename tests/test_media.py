"""Published tiles must match the simulation. Challenge cards must not give away the turn."""

import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from dro import media
from dro.stimulus import CANVAS, render

ROOT = Path(__file__).resolve().parents[1]


def test_spoiler_free_cards_and_matching_inputs(tmp_path):
    log = {
        "stem": "2026-11-12-2", "run": 2, "date": "2026-11-12",
        "question": "Squash or merge commit?", "a": "squash", "b": "merge commit",
    }
    media.build_media(ROOT, tmp_path, [log])
    for side in ("a", "b"):
        with Image.open(tmp_path / "stimuli" / f"2026-11-12-2-{side}.png") as tile:
            assert tile.size == (CANVAS, CANVAS) and tile.mode == "L"
            np.testing.assert_array_equal(np.asarray(tile, dtype=np.float32) / 255, render(log[side]))
    cards = tmp_path / "cards"
    for name in ("home", "fly-gate", "github", "2026-11-12-2"):
        with Image.open(cards / f"{name}.png") as card:
            assert card.size == ((1280, 640) if name == "github" else (1200, 630))
            assert max(card.getextrema()[0]) > 220
    before = (cards / "2026-11-12-2.png").read_bytes()
    media.build_media(ROOT, tmp_path, [dict(log, winner="squash", toward_a=17, toward_b=0)])
    assert before == (cards / "2026-11-12-2.png").read_bytes()


def test_image_options_cannot_publish_pictures_outside_the_repository(tmp_path):
    folder = tmp_path / "queue"
    folder.mkdir()
    Image.new("RGB", (30, 30), "red").save(tmp_path / "other.png")
    with pytest.raises(ValueError, match="inside the project"):
        media._option(folder, "../other.png")
    Image.new("L", (8, 8), 90).save(folder / "option.png")
    tile = media._option(folder, "option.png")
    assert tile.size == (CANVAS, CANVAS) and tile.getextrema() == (90, 90)


def test_clip_uses_actual_spike_totals_and_an_honest_comparison():
    log = json.loads((ROOT / "runs" / "2026-12-06.json").read_text(encoding="utf-8"))
    scenes = media._scenes(log)
    assert "51.7 Hz" in scenes[1][1] and "40.4 Hz" in scenes[1][1]
    assert scenes[3][0] == "JSON wins."
    assert "6 toward YAML" in scenes[3][1] and "14 toward JSON" in scenes[3][1]
    assert scenes[4][0] == "Contrast lost."
    panel, bars = media._panel(ROOT, "2026-12-06", log, 3, *scenes[3])
    assert panel.size == (1080, 1920)
    assert [fraction for _, fraction in bars] == [6 / 14, 1]
    assert media._scenes(dict(log, choice="undecided"))[3][0] == "A tie."
    with pytest.raises(ValueError, match="no recorded contrast"):
        media._scenes(dict(log, choice_by_input_alone=None))


def test_video_accepts_only_named_runs_and_mp4_files(tmp_path):
    for stem, name in (("../some-file", "out.mp4"), ("2026-12-06", "out.json")):
        with pytest.raises(ValueError, match="run stem"):
            media.make_video(ROOT, stem, tmp_path / name)
    assert not list(tmp_path.iterdir())
