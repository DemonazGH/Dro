"""Assemble the same Dro demo for offline use and GitHub Pages."""
import base64
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).parent
SRC = HERE / "src"


def asset(path: Path) -> str:
    return "data:image/svg+xml;base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def bundle(folder: Path) -> str:
    src = folder / "src"
    script = (src / "app.js").read_text(encoding="utf-8")
    for module in ("optics", "replay", "lab", "day"):
        script = script.replace(f"__{module.upper()}__", (src / f"{module}.js").read_text(encoding="utf-8"))
    for name in ("runs", "glyphs", "spacing", "trunc", "lens", "ink"):
        mark = f"__{name.upper()}__"
        assert script.count(mark) == 1, mark
        raw = (folder / "tables" / f"{name}.json").read_text(encoding="utf-8")
        data = json.loads(raw)
        if name == "runs":
            # Use the actual public text of each edition, excluding editorial notes.
            for run in data["runs"]:
                post = (folder.parents[1] / "runs" / (run["id"] + ".md")).read_text(encoding="utf-8")
                paragraphs = post.split("--- notes", 1)[0].strip().split("\n\n")
                run["excerpt"] = paragraphs[1] if paragraphs[0] == run["question"] else paragraphs[0]
            raw = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        script = script.replace(mark, raw.replace("<", r"\u003c"))
    return script


def template(folder: Path, *, script: str, logo: str, fly: str, home: str, meta: str = "", **attrs: str) -> str:
    page = (folder / "src/page.html").read_text(encoding="utf-8")
    page = page.replace("__CSS__", (folder / "src/styles.css").read_text(encoding="utf-8"))
    page = page.replace("__LOGO__", logo).replace("__FLY__", fly)
    page = page.replace("__HOME__", home).replace("__META__", meta)
    for key in ("a_src", "b_src", "replay_src", "log_href", "job_href"):
        attr = f' {key.split("_")[1]}="{attrs[key]}"' if key in attrs else ""
        page = page.replace(f"__{key.upper()}__", attr)
    return page.replace("__SCRIPT__", script)


def build() -> str:
    return template(HERE, script=f"<script>\n{bundle(HERE)}\n</script>", home="#card",
                    logo=asset(HERE.parents[1] / "web/favicon.svg"), fly=asset(SRC / "fly.svg"))


def publish(folder: Path, out: Path, address: str) -> None:
    """Keep the heavy optical tables off the daily challenge and out of the HTML."""
    out.mkdir(parents=True, exist_ok=True)
    script = bundle(folder).encode("utf-8")
    name = f"demo-{hashlib.sha256(script).hexdigest()[:12]}.js"
    (out / name).write_bytes(script)
    (out / "fly.svg").write_bytes((folder / "src/fly.svg").read_bytes())
    repo = "https://github.com/DemonazGH/Dro/blob/main/"
    description = "Угадай выбор плодовой мушки, проследи импульсы в модели и посмотри на свои слова глазами Dro."
    metadata = f"""<link rel="canonical" href="{address}interactive/">
<meta name="description" content="{description}">
<meta property="og:type" content="website">
<meta property="og:title" content="Dro · Куда повернёт муха?">
<meta property="og:description" content="{description}">
<meta property="og:url" content="{address}interactive/">
<meta property="og:image" content="{address}cards/home.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="{address}cards/home.png">"""
    # Give the first pair and its links valid destinations before JavaScript loads.
    page = template(folder, script=f'<script defer src="{name}"></script>', home="../",
                    logo="../favicon.svg", fly="fly.svg", replay_src="fly.svg", meta=metadata + "\n",
                    a_src="../stimuli/2026-11-20-a.png", b_src="../stimuli/2026-11-20-b.png",
                    log_href=repo + "runs/2026-11-20.json", job_href=repo + "questions.json")
    (out / "index.html").write_text(page, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    output = HERE / "index.html"
    output.write_text(build(), encoding="utf-8", newline="\n")
    print(output.name, output.stat().st_size, "bytes")
