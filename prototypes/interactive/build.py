"""Assemble the offline Dro demo. Run from any directory with Python 3.10+."""
import base64
import json
from pathlib import Path

HERE = Path(__file__).parent
SRC = HERE / "src"


def asset(path: Path) -> str:
    return "data:image/svg+xml;base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def build() -> str:
    page = (SRC / "page.html").read_text(encoding="utf-8")
    page = page.replace("__CSS__", (SRC / "styles.css").read_text(encoding="utf-8"))
    page = page.replace("__LOGO__", asset(HERE.parents[1] / "web/favicon.svg"))
    page = page.replace("__FLY__", asset(SRC / "fly.svg"))
    script = (SRC / "app.js").read_text(encoding="utf-8")
    for module in ("optics", "replay", "lab", "day"):
        script = script.replace(f"__{module.upper()}__", (SRC / f"{module}.js").read_text(encoding="utf-8"))
    for name in ("runs", "glyphs", "spacing", "trunc", "lens", "ink"):
        mark = f"__{name.upper()}__"
        assert script.count(mark) == 1, mark
        raw = (HERE / "tables" / f"{name}.json").read_text(encoding="utf-8")
        data = json.loads(raw)
        if name == "runs":
            # Use the actual public text of each edition, excluding editorial notes.
            for run in data["runs"]:
                post = (HERE.parents[1] / "runs" / (run["id"] + ".md")).read_text(encoding="utf-8")
                paragraphs = post.split("--- notes", 1)[0].strip().split("\n\n")
                run["excerpt"] = paragraphs[1] if paragraphs[0] == run["question"] else paragraphs[0]
            raw = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        script = script.replace(mark, raw.replace("<", r"\u003c"))
    return page.replace("__JS__", script)


if __name__ == "__main__":
    output = HERE / "index.html"
    output.write_text(build(), encoding="utf-8", newline="\n")
    print(output.name, output.stat().st_size, "bytes")
