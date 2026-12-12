"""The same grayscale option pictures for the simulation and the site.

Keep the renderer independent of the graph and its scientific dependencies.
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

CANVAS = 96  # side of the square picture an option is drawn on, in pixels
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp"}


def draw_option(option: str, base_dir: Path = Path(".")) -> Image.Image:
    """Draw a short text or load a supplied picture, before measuring contrast."""
    path = base_dir / option
    if Path(option).suffix.lower() in IMAGE_SUFFIXES and path.is_file():
        with Image.open(path) as source:
            return source.convert("L").resize((CANVAS, CANVAS), Image.Resampling.BOX)

    image = Image.new("L", (CANVAS, CANVAS), 255)
    draw = ImageDraw.Draw(image)
    words = option.split() or [option]
    # Largest font at which the wrapped text still fits the canvas.
    for size in range(40, 7, -2):
        font = ImageFont.load_default(size=size)
        lines, line = [], ""
        for word in words:
            candidate = f"{line} {word}".strip()
            if draw.textlength(candidate, font=font) <= CANVAS - 4 or not line:
                line = candidate
            else:
                lines.append(line)
                line = word
        lines.append(line)
        text = "\n".join(lines)
        left, top, right, bottom = draw.multiline_textbbox((0, 0), text, font=font)
        if right - left <= CANVAS - 4 and bottom - top <= CANVAS - 4:
            break
    position = ((CANVAS - (right - left)) / 2 - left, (CANVAS - (bottom - top)) / 2 - top)
    draw.multiline_text(position, text, fill=0, font=font, align="center")
    return image
