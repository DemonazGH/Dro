"""Build the static Dro site, challenge archive, sharing cards and feeds."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import shutil
import struct
import sys
import xml.etree.ElementTree as ET
from email.utils import format_datetime
from pathlib import Path

from prototypes.interactive.build import publish as publish_interactive

from . import pages
from .challenge import challenge
from .logs import log_order, next_question, run_logs, split_post
from .media import build_media
from .pages import ADDRESS, CHANNEL, REPOSITORY, long_date, text


def png_size(path: Path) -> tuple[int, int]:
    """Width and height of a PNG file, read from its header."""
    with open(path, "rb") as handle:
        header = handle.read(24)
    return struct.unpack(">II", header[16:24])


def load(log: Path) -> dict:
    """One decision, with what the page needs from its log and its post."""
    record = json.loads(log.read_text(encoding="utf-8"))
    day, number = log_order(log)
    options, toward, choice = record["options"], record["steering_spikes_toward"], record["choice"]
    decision = {
        "stem": log.stem,
        "date": day,
        "run": number,
        "question": record["question"],
        "a": options["a"],
        "b": options["b"],
        "toward_a": toward["a"],
        "toward_b": toward["b"],
        "choice": choice,
        "winner": options.get(choice),
        "by_input": record.get("choice_by_input_alone"),
        "input_a": record.get("input_rate_hz", {}).get("a"),
        "input_b": record.get("input_rate_hz", {}).get("b"),
        "picture_hashes": record.get("picture_sha256", {}),
        "repeatability": record.get("repeatability"),
        "picture": None,
        "post": [],
        "footer": [],
    }
    picture = log.with_suffix(".png")
    if picture.exists():
        decision["picture"] = (picture.name, *png_size(picture))
    post = log.with_suffix(".md")
    if post.exists():
        try:
            body, footer = split_post(post.read_text(encoding="utf-8"))
        except ValueError:
            print(f"Skipping incomplete post {post.name}", file=sys.stderr)
        else:
            decision["post"] = [part.strip() for part in body.split("\n\n") if part.strip()]
            decision["footer"] = footer.splitlines()
    return decision


def group_id(run: dict) -> str:
    """An order-independent anchor, stable when a rematch swaps the sides."""
    pair = json.dumps(sorted((run["a"], run["b"])), ensure_ascii=False)
    return "pair-" + hashlib.sha256(pair.encode()).hexdigest()[:16]


def run_path(run: dict) -> str:
    return f"decisions/{run['stem']}/"


def run_date(run: dict) -> str:
    stamp = long_date(run["date"])
    return stamp if run["run"] == 1 else f"{stamp} · Run {run['run']}"


def scores(run: dict) -> str:
    """Spell out which count goes with which option, including ties."""
    order = ("b", "a") if run["choice"] == "b" else ("a", "b")
    parts = []
    for side in order:
        label = {"json": "JSON", "yaml": "YAML"}.get(run[side], run[side])
        parts.append(f"{label} {run['toward_' + side]}")
    if run["choice"] == "undecided":
        parts.append("undecided")
    return " · ".join(parts)


def archive(groups: dict, base: str, *, preview: bool) -> str:
    """Group rematches together without spoiling a new visitor's first guess."""
    rows = []
    heading = "h3" if preview else "h2"
    for position, (anchor, group) in enumerate(groups.items()):
        current = group[0]
        if preview and position == 0:
            continue
        if preview and len(rows) == 4:
            break
        links = "".join(
            f'<li><a href="{base}{run_path(r)}">{run_date(r)}</a> · {text(scores(r))}</li>'
            for r in group
        )
        tag = f" · Rematch {len(group) - 1}" if len(group) > 1 else ""
        rows.append(f"""
        <li id="{anchor}" class="past-run">
          <div><time datetime="{current['date']}">{run_date(current)}</time>{tag}
            <{heading}><a href="{base}{run_path(current)}">{text(current['question'])}</a></{heading}></div>
          <details><summary>{'Compare runs' if len(group) > 1 else 'See score'}</summary>
            <ul>{links}</ul></details>
        </li>""")
    if preview:
        return f"""
<section id="archive" class="journal">
  <div class="wrap">
    <p class="eyebrow">From the archive</p>
    <h2 class="section-title">Try another decision</h2>
    <ul class="past-list">{''.join(rows)}</ul>
    <a class="read-more" href="archive/">Explore all decisions →</a>
  </div>
</section>"""
    return f"""
<article class="wrap journal">
  <p class="eyebrow">The decision archive</p>
  <h1>Every turn, including the ties.</h1>
  <p class="intro">Play a question or open its score. When a question returns, compare the
    steering spikes for each option across all its runs.</p>
  <ul class="past-list">{''.join(rows)}</ul>
</article>"""


def document(path: str, title: str, description: str, content: str, *, stem: str = "", card: str = "home",
             noindex: bool = False, interactive: bool = False) -> str:
    base = ADDRESS if noindex else "../" * path.count("/")
    canonical = ADDRESS + path
    home = base or "./"
    nav = []
    routes = [("", "Today"), ("archive/", "Archive"), ("how-it-works/", "The science"), ("fly-gate/", "Fly Gate")]
    if interactive:
        routes.insert(1, ("interactive/", "Demo"))
    for route, label in routes:
        current = ' aria-current="page"' if path == route else ""
        nav.append(f'<a href="{base + route if route else home}"{current}>{label}</a>')
    if CHANNEL:
        nav.append(f'<a class="site-follow" href="{text(CHANNEL)}">Telegram</a>')
    head = (f'<meta name="dro-run" content="{text(stem)}">\n<script src="{base}challenge.js" defer></script>'
            if stem else "")
    canonical_tag = '<meta name="robots" content="noindex">' if noindex else f'<link rel="canonical" href="{canonical}">'
    card_alt = text("Dro · " + (title.split(" | ")[0] if card != "home" else "Can you predict a fruit fly’s turn?"))
    title, description = text(title), text(description)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="google-site-verification" content="G_kHqV1G_9zZIfX6Bnp8746I9F4PplDgJFm5Tp7bgIU">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<meta name="theme-color" media="(prefers-color-scheme: light)" content="#f6f3ec">
<meta name="theme-color" media="(prefers-color-scheme: dark)" content="#0b0b0d">
<title>{title}</title>
<meta name="description" content="{description}">
{canonical_tag}
<link rel="alternate" type="application/rss+xml" href="{base}feed.xml" title="Dro daily challenges">
<meta property="og:site_name" content="Dro">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{description}">
<meta property="og:type" content="website">
<meta property="og:url" content="{canonical}">
<meta property="og:image" content="{ADDRESS}cards/{card}.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{card_alt}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{title}">
<meta name="twitter:description" content="{description}">
<meta name="twitter:image" content="{ADDRESS}cards/{card}.png">
<meta name="twitter:image:alt" content="{card_alt}">
<link rel="icon" href="{base}favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="{base}style.css">
<link rel="stylesheet" href="{base}pages.css">
{head}
</head>
<body>
<a class="skip" href="#content">Skip to content</a>
<header class="site-header">
  <div class="wrap site-bar">
    <a class="site-brand" href="{home}"><img width="44" height="44" src="{base}logo.svg" alt="">Dro<span class="brand-note">Chief Fruit Officer</span></a>
    <nav class="site-nav" aria-label="Primary">{''.join(nav)}</nav>
  </div>
</header>
<main id="content" class="page-main">
{content}
</main>
<footer class="site-footer">
  <div class="wrap">
    <nav aria-label="Resources">
      <a href="{REPOSITORY}">Code and logs</a>
      <a href="{REPOSITORY}/issues/new?template=suggest-question.yml">Suggest a question</a>
      <a href="{base}what-went-wrong/">What we got wrong</a>
      <a href="{base}portraits/">Portraits</a>
      <a href="{base}feed.xml">RSS feed</a>
    </nav>
    <p>Dro is a simulation of a fruit fly’s wiring diagram. It can’t read, think or give advice.
    Predictions stay in this browser. Clear site data to erase your score.</p>
    <p>MaleCNS v1.0 · FlyEM Project Team at HHMI Janelia, Cambridge Connectomics Group,
    MRC Laboratory of Molecular Biology and Google Research ·
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a> · Berg et al., Cell (2026).
    Neuron model · Shiu et al., Nature (2024). Code ·
    <a href="{REPOSITORY}/blob/main/LICENSE">MIT</a>.</p>
  </div>
</footer>
</body>
</html>
"""


def write_feeds(out: Path, paths: list[str], decisions: list[dict]) -> None:
    urlset = ET.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    for path in paths:
        ET.SubElement(ET.SubElement(urlset, "url"), "loc").text = ADDRESS + path
    rss = ET.Element("rss", version="2.0")
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = "Dro · Daily fruit fly challenges"
    ET.SubElement(channel, "link").text = ADDRESS
    ET.SubElement(channel, "description").text = "Predict the next turn of a simulated fruit fly."
    ET.SubElement(channel, "language").text = "en"
    for r in reversed(decisions[-50:]):
        item = ET.SubElement(channel, "item")
        url = ADDRESS + run_path(r)
        ET.SubElement(item, "title").text = f"{r['question']} · {run_date(r)}"
        ET.SubElement(item, "link").text = url
        ET.SubElement(item, "guid", isPermaLink="true").text = url
        day = dt.datetime.fromisoformat(r["date"]).replace(tzinfo=dt.timezone.utc)
        ET.SubElement(item, "pubDate").text = format_datetime(day, usegmt=True)
        ET.SubElement(item, "description").text = (
            f"Pick “{r['a']}” or “{r['b']}” before revealing the steering spikes. "
            "Dro sees contrast in the pictures and cannot read the words.")
    for name, xml in (("sitemap.xml", urlset), ("feed.xml", rss)):
        ET.indent(xml)
        ET.ElementTree(xml).write(out / name, encoding="utf-8", xml_declaration=True)


def build(root: Path, out: Path) -> dict:
    runs = root / "runs"
    decisions = [load(log) for log in run_logs(runs)]
    if not decisions:
        raise FileNotFoundError(f"no run logs in {runs}")
    (out / "runs").mkdir(parents=True, exist_ok=True)
    for r in decisions:
        if r["picture"]:
            name = r["picture"][0]
            shutil.copyfile(runs / name, out / "runs" / name)
    for name in ("style.css", "pages.css", "challenge.js", "favicon.svg", "logo.svg"):
        shutil.copyfile(root / "web" / name, out / name)
    shutil.copyfile(root / "docs" / "sample-portrait" / "grace.png", out / "portrait.png")
    (out / ".nojekyll").touch()
    build_media(root, out, decisions)

    groups = {}
    for run in reversed(decisions):
        groups.setdefault(group_id(run), []).append(run)
    queue_file = root / "questions.json"
    queue = json.loads(queue_file.read_text(encoding="utf-8")) if queue_file.exists() else []
    waiting = sum(group_id(entry) not in groups for entry in queue)
    upcoming = next_question(queue, runs)["question"] if queue else None
    paths = []
    demo = root / "prototypes" / "interactive"
    interactive = demo.is_dir()
    if interactive:
        publish_interactive(demo, out / "interactive", ADDRESS)
        paths.append("interactive/")

    def emit(path: str, *args, **kwargs):
        location = out / path
        location.mkdir(parents=True, exist_ok=True)
        (location / "index.html").write_text(document(path, *args, interactive=interactive, **kwargs), encoding="utf-8")
        paths.append(path)

    def play(index: int, *, home: bool = False) -> str:
        run = decisions[index]
        latest = run is decisions[-1]
        anchor = group_id(run)
        base = "" if home else "../../"
        another = decisions[index - 1] if len(decisions) > 1 else None
        return challenge(
            run, base=base, url=ADDRESS + run_path(run), today=latest,
            next_url=base + run_path(another) if another else "",
            related_url=f"{base}archive/#{anchor}" if len(groups[anchor]) > 1 else "",
            channel=CHANNEL, repository=REPOSITORY, upcoming=upcoming if latest else None,
            latest_date=decisions[-1]["date"],
        )

    newest = decisions[-1]
    emit("", "Dro | Predict a simulated fruit fly’s daily decision",
         "Two pictures, 165,122 simulated neurons and one question a day. Guess where Dro turns, compare your score with image contrast and see every run.",
         play(len(decisions)-1, home=True) + pages.home(decisions) + archive(groups, "", preview=True),
         stem=newest["stem"])
    emit("archive/", "Every fruit fly decision and rematch | Dro",
         "Play past questions, see labelled steering spikes and compare repeat runs of the same two images.",
         archive(groups, "../", preview=False))
    for index, run in enumerate(decisions):
        emit(run_path(run), f"{run['question']} | Dro · {run_date(run)}",
             f"{run_date(run)} · {run['question']} Guess which way the simulated fruit fly turned. Reveal the spikes, the contrast prediction and the full run log.",
             play(index), stem=run["stem"], card=run["stem"])
    for route, title, description, body in pages.features(decisions):
        emit(route, title + " | Dro", description, body, card="fly-gate" if route == "fly-gate/" else "home")
    (out / "404.html").write_text(document(
        "404.html", "Page not found | Dro", "Find today’s challenge or browse the archive.",
        f'<article class="wrap journal"><h1>This page flew away.</h1><p><a href="{ADDRESS}">Today’s question</a> · '
        f'<a href="{ADDRESS}archive/">All decisions</a></p></article>', noindex=True, interactive=interactive), encoding="utf-8")
    write_feeds(out, paths, decisions)
    return {"decisions": len(decisions), "newest": newest["stem"], "waiting": waiting}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the website from the run logs.")
    parser.add_argument("--root", type=Path, default=Path("."), help="the repository")
    parser.add_argument("--out", type=Path, default=Path("_site"))
    args = parser.parse_args(argv)
    print(f"{args.out}: {build(args.root, args.out)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
