"""Generate Dro's static share cards and option tiles from the local run logs.

The site build uses only Pillow. The optional vertical clip additionally uses
imageio-ffmpeg. Neither task loads the graph, re-runs a trial or posts online.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import io
import json
import re
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .drawing import IMAGE_SUFFIXES, draw_option

INK = "#0b0b0d"
PAPER = "#f6f3ec"
AMBER = "#ffb000"
MUTED = "#bab7b0"
LINE = "#38383d"
FACES = {
    "display": ("DejaVuSerif-Bold.ttf", "georgiab.ttf", "LiberationSerif-Bold.ttf"),
    "body": ("DejaVuSans.ttf", "segoeui.ttf", "LiberationSans-Regular.ttf"),
    "mono": ("DejaVuSansMono.ttf", "consola.ttf", "LiberationMono-Regular.ttf"),
}


@lru_cache(maxsize=80)
def _font(face: str, size: int) -> ImageFont.FreeTypeFont:
    for name in FACES[face]:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size=size)


def _headline(draw: ImageDraw.ImageDraw, text: str, box: tuple[int, int, int, int], *,
              size: int = 102, face: str = "display", color: str = PAPER, max_lines: int = 4) -> None:
    """Fit mixed-length questions to a fixed rectangle, centering vertically."""
    x, y, width, height = box
    text = " ".join(text.split())
    for px in range(size, 17, -4):
        font = _font(face, px)
        lines = [""]
        for word in text.split():
            trial = (lines[-1] + " " + word).strip()
            if lines[-1] and font.getlength(trial) > width:
                lines.append(word)
            else:
                lines[-1] = trial
        label = "\n".join(lines)
        spacing = px // 5
        l, t, r, b = draw.multiline_textbbox((0, 0), label, font=font, spacing=spacing)
        if r - l <= width and b - t <= height and len(lines) <= max_lines:
            break
    else:
        # Exceptional unbroken text should never cover the mascot or the score.
        label = text[:80]
        while label and font.getlength(label + "...") > width:
            label = label[:-1]
        label += "..."
        l, t, r, b = font.getbbox(label)
    draw.multiline_text((x - l, y + (height - (b - t)) // 2 - t), label, fill=color, font=font, spacing=spacing)


def _card(logo: Image.Image, section: str, title: str, invitation: str,
          *, stamp: str = "FLYCORP", github: bool = False) -> Image.Image:
    width, height = (1280, 640) if github else (1200, 630)
    card = Image.new("RGB", (width, height), INK)
    draw = ImageDraw.Draw(card)
    card.paste(logo, (width - logo.width - 14, (height - logo.height) // 2))
    draw.text((64, 75), "Dro", font=_font("display", 58), fill=PAPER, anchor="lm")
    draw.line((210, 47, 210, 101), fill=LINE, width=2)
    draw.text((238, 76), section, font=_font("mono", 26), fill=AMBER, anchor="lm")
    draw.text((width - 64, 76), stamp, font=_font("mono", 25), fill=MUTED, anchor="rm")
    for y in (139, height - 122):
        draw.line((64, y, width - 64, y), fill=LINE, width=2)
    _headline(draw, title, (64, 179, width - 495, height - 340), max_lines=4 if len(title) > 40 else 2)
    _headline(draw, invitation, (64, height - 106, width - 128, 80),
              face="body", size=37, color=AMBER, max_lines=1)
    return card


def _option(root: Path, label: str) -> Image.Image:
    """Only queue images inside the repository may become public site tiles."""
    if Path(label).suffix.lower() in IMAGE_SUFFIXES:
        if not (root / label).resolve().is_relative_to(root.resolve()):
            raise ValueError("An image option must stay inside the project.")
    return draw_option(label, root)


def build_media(root: Path, out: Path, decisions: list[dict]) -> None:
    """Write all challenge inputs and spoiler-free social cards into the site."""
    cards, stimuli = out / "cards", out / "stimuli"
    cards.mkdir(parents=True, exist_ok=True)
    stimuli.mkdir(parents=True, exist_ok=True)
    with Image.open(root / "web" / "logo.png") as original:
        logo = original.resize((432, 432), Image.Resampling.LANCZOS)
    _card(logo, "DAILY CHALLENGE", "Can you predict a fruit fly’s turn?",
          "165,122 simulated neurons. Two pictures. One decision a day.").save(cards / "home.png")
    _card(logo, "FLY GATE", "LGTM. I did not read it.",
          "A simulated fruit fly comments on your pull request.", stamp="GITHUB ACTION").save(cards / "fly-gate.png")
    _card(logo, "OPEN SOURCE", "A fruit fly with a job in CI.",
          "Simulate 165,122 neurons in Python. Try Fly Gate on GitHub.",
          stamp="DemonazGH / Dro", github=True).save(cards / "github.png")
    for decision in decisions:
        stem = decision["stem"]
        for side in ("a", "b"):
            tile = _option(root, decision[side])
            expected = decision.get("picture_hashes", {}).get(side)
            if expected and hashlib.sha256(tile.tobytes()).hexdigest() != expected:
                raise ValueError(f"{stem} picture {side} differs from the original run. Check the renderer.")
            tile.save(stimuli / f"{stem}-{side}.png")
        date = dt.date.fromisoformat(decision["date"])
        stamp = f"{date.day} {date:%b %Y}".upper()
        if decision.get("run", 1) > 1:
            stamp += f"  /  RUN {decision['run']}"
        _card(logo, "DAILY CHALLENGE", decision["question"],
              "Which way did the simulated fruit fly turn?", stamp=stamp).save(cards / f"{stem}.png")


# The clip is an optional release asset. Timed reveals use only values in the
# chosen log. Bar animation illustrates totals, never simulated spike timing.
VIDEO_SIZE = (1080, 1920)
FPS = 24


def _scenes(log: dict) -> list[tuple[str, str]]:
    a, b = (log["options"][k].upper() for k in ("a", "b"))
    choice, contrast = log["choice"], log.get("choice_by_input_alone")
    if contrast not in ("a", "b", "tie") or not log.get("input_rate_hz"):
        raise ValueError("This run has no recorded contrast comparison. Choose a newer run.")
    if len(log["trials"]) != 2 or log["duration_ms_per_trial"] != 1000:
        raise ValueError("The clip needs the two one-second trials of a daily run.")
    if choice == "undecided":
        outcome, lesson = "A tie.", "No winner."
    else:
        outcome = log["options"][choice].upper() + " wins."
        lesson = "Same contrast." if contrast == "tie" else ("Contrast won." if choice == contrast else "Contrast lost.")
    spikes = log["steering_spikes_toward"]
    inputs = log["input_rate_hz"]
    return [
        (log["question"], "Dro is a simulated fruit fly. It can’t read. Which picture will it turn toward?"),
        ("Picture contrast", f"The model turns contrast into input. {a} got {inputs['a']:g} Hz and {b} got {inputs['b']:g} Hz."),
        ("Swap sides.", "Each trial lasts one second. Swapping the pictures helps control for side bias."),
        (outcome, f"Count steering spikes across both trials. {spikes['a']} toward {a}, {spikes['b']} toward {b}."),
        (lesson, "These dots show neural activity. Dro reacted to light and dark. It knew nothing about the words."),
    ]


def _panel(root: Path, stem: str, log: dict, number: int,
           title: str, caption: str) -> tuple[Image.Image, list[tuple[int, float]]]:
    frame = Image.new("RGB", VIDEO_SIZE, INK)
    with Image.open(root / "web" / "logo.png") as logo:
        frame.paste(logo.resize((146, 146), Image.Resampling.LANCZOS), (49, 88))
    draw = ImageDraw.Draw(frame)
    draw.text((210, 156), "Dro", font=_font("display", 72), fill=PAPER, anchor="lm")
    draw.text((984, 160), log["date"], font=_font("mono", 32), fill=MUTED, anchor="rm")
    tag = ["PICK A PICTURE", "INPUT RATE", "TWO TRIALS", "STEERING SPIKES", "THE ACTIVITY LOG"][number]
    draw.text((82, 311), f"0{number + 1}  /  {tag}", font=_font("mono", 37), fill=AMBER, anchor="lm")
    _headline(draw, title, (82, 370, 888, 277), size=109)
    bars = []
    if number in (0, 2):
        labels = (("a", "b"),) if number == 0 else tuple((t["left_eye"], t["right_eye"]) for t in log["trials"])
        width = 392 if number == 0 else 214
        for row, sides in enumerate(labels):
            y = 755 if number == 0 else 719 + 270 * row
            for x, key in zip((290, 752), sides):
                tile = _option(root, log["options"][key])
                frame.paste(tile.resize((width, width), Image.Resampling.NEAREST), (x - width // 2, y))
            if number == 2:
                draw.text((521, y + 107), f"TRIAL {row + 1}", font=_font("mono", 33), fill=AMBER, anchor="mm")
        if number == 2:
            for x, label in ((290, "LEFT EYE"), (752, "RIGHT EYE")):
                draw.text((x, 669), label, font=_font("mono", 31), fill=MUTED, anchor="mm")
    elif number in (1, 3):
        values = log["input_rate_hz"] if number == 1 else log["steering_spikes_toward"]
        largest = max(values["a"], values["b"], 1)
        for key, y in (("a", 775), ("b", 1030)):
            _headline(draw, log["options"][key].upper(), (82, y - 64, 540, 116), face="body", size=57)
            unit = " Hz" if number == 1 else ""
            draw.text((963, y), f"{values[key]:g}{unit}", font=_font("mono", 65), fill=PAPER, anchor="rm")
            draw.rounded_rectangle((82, y + 75, 962, y + 109), radius=17, fill=LINE)
            bars.append((y + 75, values[key] / largest))
    else:
        with Image.open(root / "runs" / f"{stem}.png") as plot:
            plot.thumbnail((924, 576), Image.Resampling.LANCZOS)
            frame.paste(plot, ((1080 - plot.width) // 2, 930 - plot.height // 2))
    _headline(draw, caption, (82, 1260, 878, 269), face="body", size=50)
    draw.line((82, 1575, 963, 1575), fill=LINE, width=3)
    draw.text((82, 1634), "demonazgh.github.io/Dro/", font=_font("mono", 43), fill=AMBER, anchor="lm")
    draw.text((82, 1712), "MaleCNS v1.0  /  CC BY 4.0", font=_font("mono", 29), fill=MUTED, anchor="lm")
    return frame, bars


def make_video(root: Path, stem: str, output: Path) -> None:
    """Write a vertical, silent MP4 plus matching text captions for a recorded decision."""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}(?:-\d+)?", stem) or output.suffix.lower() != ".mp4":
        raise ValueError("Supply a run stem such as 2026-12-06 and an .mp4 destination.")
    log = json.loads((root / "runs" / f"{stem}.json").read_text(encoding="utf-8"))
    scenes = _scenes(log)
    try:
        from imageio_ffmpeg import get_ffmpeg_exe
    except ImportError as exc:
        raise RuntimeError("The optional clip needs 'pip install imageio-ffmpeg'.") from exc
    output.parent.mkdir(exist_ok=True, parents=True)
    captions = []
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        folder = Path(temp)
        command = [
            get_ffmpeg_exe(), "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS),
            "-vcodec", "png", "-i", "pipe:0", "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-preset", "fast", "-crf", "17", "-movflags", "+faststart",
            "-metadata", f"comment={log.get('attribution', '')}", "clip.mp4",
        ]
        with subprocess.Popen(command, cwd=folder, stdin=subprocess.PIPE) as encoder:
            for i, (title, caption) in enumerate(scenes):
                panel, bars = _panel(root, stem, log, i, title, caption)
                # Only the first second of a chart moves. Repeat its last
                # frame for the remaining time without rendering it again.
                for f in range(4 * FPS):
                    if f == 0 or (bars and f < FPS):
                        img = panel.copy()
                        draw = ImageDraw.Draw(img)
                        for y, ratio in bars:
                            width = round(880 * ratio * (1 - (1 - (f + 1) / FPS) ** 3))
                            if width:
                                draw.rounded_rectangle((82, y, 82 + width, y + 34),
                                                       radius=min(width // 2, 17), fill=AMBER)
                        frame = io.BytesIO()
                        img.save(frame, format="PNG", compress_level=1)
                    encoder.stdin.write(frame.getvalue())
                start = i * 4
                captions.append(f"{i + 1}\n00:00:{start:02},000 --> 00:00:{start + 4:02},000\n{title}\n{caption}\n")
        if encoder.returncode:
            raise subprocess.CalledProcessError(encoder.returncode, command)
        (folder / "clip.mp4").replace(output)
    output.with_suffix(".srt").write_text("\n".join(captions), encoding="utf-8")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Create an optional vertical video from one public decision.")
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--run", default="2026-12-06", help="run stem (defaults to YAML or JSON)")
    parser.add_argument("--video", type=Path, required=True, help="output MP4 file")
    args = parser.parse_args(argv)
    make_video(args.root, args.run, args.video)
    print(f"Wrote {args.video} and {args.video.with_suffix('.srt')}")


if __name__ == "__main__":
    main()
