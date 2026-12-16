"""Re-run recorded decisions with their logged seeds and write the tables the page uses.

Run from the repository root, with the graph built in ``data/compiled``::

    python prototypes/interactive/export.py prototypes/interactive/tables
    python prototypes/interactive/export.py prototypes/interactive/tables --reference /tmp/reference

The script checks trial counts, inputs and decisions against the logs.
Spike times are reconstructed from the seed. The logs only contain counts.
``--reference`` also writes what ``check.js`` compares the browser against.
"""
import argparse
import base64
import io
import json
import random
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from dro.decide import STEERING_TYPES, _side_indices, decide  # noqa: E402
from dro.drawing import CANVAS, draw_option  # noqa: E402
from dro.graph import load  # noqa: E402
from dro.refill import catalog  # noqa: E402
from dro.stimulus import INPUT_TYPE, PATCH, local_contrast, render, views  # noqa: E402

RUNS = ["2026-12-14", "2026-12-11", "2026-11-20", "2026-11-15", "2026-12-06", "2026-11-13", "2026-12-13", "2026-11-27"]
SIZES = range(40, 7, -2)  # the font sizes dro/drawing.py tries
CHARS = "".join(chr(code) for code in range(32, 127))


def compact(value) -> str:
    return json.dumps(value, separators=(",", ":"))


def png(image: Image.Image) -> str:
    buffer = io.BytesIO()
    image.save(buffer, "PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


def cell_views(eye: dict) -> tuple[dict, dict]:
    """Each input cell's weight over the 32 x 32 patches, and where its view is centred.

    Eye columns that share a patch are added up, which leaves the weighted
    mean and variance unchanged.
    """
    small = CANVAS // PATCH
    centres, lens = {}, {}
    for side in "LR":
        view = eye[side]
        weights = view.weights.tocsc()
        patch = view.rows * small + view.cols
        centres[side], lens[side] = [], []
        for cell in range(weights.shape[1]):
            column = weights.getcol(cell)
            total = np.zeros(small * small)
            np.add.at(total, patch[column.indices], column.data)
            seen = np.flatnonzero(total)
            weight = total[seen]
            # Keep the rig's original precision. Rounding or renormalizing these
            # weights can change which tenth of a hertz is shown in the log.
            lens[side].append([seen.tolist(), weight.tolist()])
            rows, cols = np.divmod(seen, small)
            x, y = float((cols * weight).sum()), float((rows * weight).sum())
            spread = float(np.sqrt(((cols - x) ** 2 * weight).sum() + ((rows - y) ** 2 * weight).sum()))
            centres[side].append([round(x / (small - 1), 4), round(y / (small - 1), 4), round(spread / small, 4)])
    return centres, lens


def replay(graph, eye: dict, stem: str) -> dict:
    """One recorded decision, run again with its seed and compared with its log."""
    log = json.loads(Path(f"runs/{stem}.json").read_text(encoding="utf-8"))
    a, b = log["options"]["a"], log["options"]["b"]
    record, results = decide(graph, log["question"], a, b, seed=log["seed"])
    # Checking both trials catches errors that cancel out after the eye swap.
    fields = (
        "graph", "model", "duration_ms_per_trial", "max_input_rate_hz", "steering_types",
        "trials", "steering_spikes_toward", "choice", "input_rate_hz", "choice_by_input_alone",
    )
    if "picture_sha256" in log:  # Older logs predate picture hashes.
        fields += ("picture_sha256",)
    for field in fields:
        if record[field] != log[field]:
            raise SystemExit(f"{stem}: replay differs from the log in {field}")
    print(stem, log["question"], record["steering_spikes_toward"], "matches the log")

    meta = graph.meta
    kind = meta["type"].fillna("").to_numpy(dtype=str)
    side_of = meta["somaSide"].fillna("").to_numpy(dtype=str)
    steer = {side: _side_indices(graph, STEERING_TYPES, side) for side in "LR"}
    pictures = {"a": render(a), "b": render(b)}
    rate = {
        side: {o: np.rint(local_contrast(pictures[o], eye[side]) * log["max_input_rate_hz"]).astype(int).tolist() for o in "ab"}
        for side in "LR"
    }
    trials = []
    for trial, result in zip(record["trials"], results, strict=True):
        times, who = result.spike_times_ms, result.spike_neurons
        entry = {"left": trial["left_eye"], "right": trial["right_eye"]}
        for side, name in (("L", "left"), ("R", "right")):
            entry["steer" + side] = sorted(round(float(t), 1) for t in times[np.isin(who, steer[side])])
            if len(entry["steer" + side]) != trial["steering_spikes_" + name]:
                raise SystemExit(f"{stem}: wrong spike count on the {name} in trial {trial['trial']}")
        # Everything between the input cells and the steering neurons, per half, in 20 ms bins.
        between = ~np.isin(kind[who], [INPUT_TYPE, *STEERING_TYPES])
        for side in "LR":
            entry["relay" + side] = np.histogram(times[between & (side_of[who] == side)], bins=50, range=(0, 1000))[0].tolist()
        entry["active"], entry["spikes"] = trial["neurons_active"], trial["spikes"]
        trials.append(entry)
    return {
        "id": stem, "question": log["question"], "a": a, "b": b, "choice": log["choice"],
        "toward": log["steering_spikes_toward"], "input": log["input_rate_hz"], "byInput": log["choice_by_input_alone"],
        "seed": log["seed"], "pic": {o: png(draw_option(log["options"][o])) for o in "ab"}, "rate": rate, "trials": trials,
    }


def font_tables() -> tuple[dict, dict, dict]:
    """What the font library reports and draws for every character at every size.

    ``ink`` holds each glyph's bitmap at the four half-pixel shifts a centred
    text can land on, as one byte stream: width, height, offsets + 128, pixels.
    """
    draw = ImageDraw.Draw(Image.new("L", (CANVAS, CANVAS), 255))
    glyphs, spacing, stream = {}, {}, bytearray()
    for size in SIZES:
        font = ImageFont.load_default(size=size)
        table = {"adv": [], "top": [], "bot": [], "right": [], "left": [], "asc": font.getmetrics()[0]}
        for ch in CHARS:
            left, top, right, bottom = font.getbbox(ch)
            advance = font.getlength(ch)
            assert advance == int(advance), "advances are whole pixels in this font"
            for key, value in (("adv", int(advance)), ("top", top), ("bot", bottom), ("right", right), ("left", left)):
                table[key].append(value)
        glyphs[size] = table
        one = draw.multiline_textbbox((0, 0), "A", font=font)
        two = draw.multiline_textbbox((0, 0), "A\nA", font=font)
        spacing[size] = two[3] - one[3]
        for shift_x in (0.0, 0.5):
            for shift_y in (0.0, 0.5):
                for ch in CHARS:
                    mask, (x, y) = font.getmask2(ch, mode="L", anchor="la", start=(shift_x, shift_y))
                    width, height = mask.size
                    stream += bytes([width, height, x + 128, y + 128]) + (bytes(mask) if width and height else b"")
    ink = {"sizes": list(SIZES), "first": 32, "last": 126, "data": base64.b64encode(bytes(stream)).decode()}
    return glyphs, spacing, ink


def reference(eye: dict, out: Path) -> None:
    """Pictures and input rates of many texts, for checking the browser against the rig."""
    labels = {q[key] for q in json.loads(Path("questions.json").read_text(encoding="utf-8")) for key in "ab"}
    labels.update(label for idea in catalog(Path(".")) for label in (idea.a, idea.b))
    awkward = [
        "yes", "jam", "joy", "you", "yaml", "json", "j", "y", "Wj", "il", "I", "42", "to be or not to be", "a b c d e f g h",
        "mmmmmmmm", "supercalifragilistic", "antidisestablishmentarianism", "the quick brown fox jumps", "hello world again",
        "(maybe)", "/\\/\\", "Q?", "f_g", "yyy jjj", "x", "", "one two three four five six seven", "j" * 40, " ".join(["yes"] * 9),
    ]
    random.seed(7)
    alphabet = "abcdefghijklmnopqrstuvwxyz ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.,!?-'/()"
    awkward += ["".join(random.choice(alphabet) for _ in range(random.randint(1, 30))).strip() for _ in range(150)]
    labels = sorted(k for k in labels | set(awkward) if all(32 <= ord(c) <= 126 for c in k))
    out.mkdir(parents=True, exist_ok=True)
    (out / "pictures.json").write_text(compact({k: np.asarray(draw_option(k)).ravel().tolist() for k in labels}))
    rates, display = {}, {}
    for label in labels:
        picture = render(label)
        left, right = [float((local_contrast(picture, eye[side]) * 150).mean()) for side in "LR"]
        rates[label] = [left, right]
        # dro.decide rounds each eye first, then the mean across both trials.
        display[label] = round((round(left, 1) + round(right, 1)) / 2, 1)
    (out / "rates.json").write_text(compact(rates))
    (out / "display.json").write_text(compact(display))
    print(len(labels), "reference texts in", out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("--graph", type=Path, default=Path("data/compiled"))
    parser.add_argument("--reference", type=Path)
    args = parser.parse_args()

    graph = load(args.graph)
    eye = views(graph)
    centres, lens = cell_views(eye)
    glyphs, spacing, ink = font_tables()
    # What the rig's float round trip does to each brightness value (dro/stimulus.py).
    values = np.arange(256, dtype=np.uint8)
    trunc = ((np.asarray(values, dtype=np.float32) / 255.0) * 255).astype(np.uint8).tolist()
    tables = {
        "runs.json": {"cells": centres, "runs": [replay(graph, eye, stem) for stem in RUNS]},
        "lens.json": lens, "glyphs.json": glyphs, "spacing.json": spacing, "ink.json": ink, "trunc.json": trunc,
    }
    args.out.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        (args.out / name).write_text(compact(table))
        print(name, (args.out / name).stat().st_size, "bytes")
    if args.reference:
        reference(eye, args.reference)


if __name__ == "__main__":
    main()
