"""Public links, dates, scores, feeds and Telegram launch safeguards."""

import json
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import pytest

from dro import channel, site
from dro.media import build_media


ROOT = Path(__file__).resolve().parents[1]


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.links = []
        self.ids = set()
        self.canonical = None
        self.meta = {}
        self.headings = []
        self.scripts = []
        self.feed(path.read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if "id" in values:
            assert values["id"] not in self.ids
            self.ids.add(values["id"])
        if tag in ("a", "link"):
            self.links.append(values["href"])
            if values.get("rel") == "canonical":
                self.canonical = values["href"]
        if tag in ("img", "script"):
            self.links.append(values["src"])
        if tag == "script":
            self.scripts.append(values["src"])
        if tag == "meta":
            self.meta[values.get("property", values.get("name"))] = values.get("content")
        if tag == "h1":
            self.headings.append(tag)


@pytest.fixture(scope="module")
def published(tmp_path_factory):
    out = tmp_path_factory.mktemp("site")
    site.build(ROOT, out)
    return out


def test_every_public_link_and_sitemap_entry(published):
    base = site.ADDRESS
    docs = {base + f.relative_to(published).as_posix().removesuffix("index.html"): Page(f)
            for f in published.rglob("index.html")}
    locs = ET.parse(published / "sitemap.xml").findall(".//{*}loc")
    assert len(locs) == len(docs) and {e.text for e in locs} == set(docs)
    assert "noindex" in (published / "404.html").read_text(encoding="utf-8")
    for address, page in docs.items():
        assert page.canonical == address
        assert len(page.headings) == 1
        assert page.meta["og:url"] == address
        assert page.meta["twitter:card"] == "summary_large_image"
        assert page.meta["og:image"] == page.meta["twitter:image"]
        assert page.meta["og:image"].startswith(base)
        assert page.meta["description"]
        assert len(page.scripts) <= 1
        for href in page.links + [page.meta["og:image"]]:
            url = urljoin(address, href)
            if urlsplit(url).netloc != urlsplit(base).netloc:
                assert url.startswith("https://")
                continue
            assert url.startswith(base), (address, href)
            dest, _, anchor = url.partition("#")
            if anchor:
                assert anchor in docs[dest].ids
            assert dest in docs or (published / dest.removeprefix(base)).is_file(), (address, dest)


def test_interactive_demo_publishes_separately_from_the_daily_challenge(published):
    home = Page(published / "index.html")
    assert "interactive/" in home.links
    assert home.scripts == ["challenge.js"]
    directory = published / "interactive"
    page = Page(directory / "index.html")
    assert "../" in page.links
    assert {"card", "replay", "eyes", "day"} <= page.ids
    assert len(page.scripts) == 1
    script = (directory / page.scripts[0]).read_text(encoding="utf-8")
    offline = (ROOT / "prototypes/interactive/index.html").read_text(encoding="utf-8")
    assert script in offline
    assert "--- notes for the editor" not in script
    assert (directory / "fly.svg").read_bytes() == (ROOT / "prototypes/interactive/src/fly.svg").read_bytes()


def test_one_challenge_per_log_and_spoiler_free_feed(published):
    stems = [p.stem for p in site.run_logs(ROOT / "runs")]
    assert len(stems) == len(list((published / "decisions").glob("*/index.html")))
    for stem in stems:
        page = Page(published / "decisions" / stem / "index.html")
        assert page.meta["dro-run"] == stem
        assert page.meta["og:image"] == site.ADDRESS + f"cards/{stem}.png"
        assert page.scripts == ["../../challenge.js"]
        for side in "ab":
            assert (published / "stimuli" / f"{stem}-{side}.png").is_file()
    items = ET.parse(published / "feed.xml").findall("channel/item")
    assert [i.findtext("guid") for i in items] == [
        site.ADDRESS + f"decisions/{stem}/" for stem in reversed(stems[-50:])]
    assert all(i.findtext("link") == i.findtext("guid") for i in items)
    assert all("Decided by" not in i.findtext("description") for i in items)


def test_second_option_winner_and_reversed_rematch():
    example = site.load(ROOT / "runs/2026-12-06.json")
    assert site.scores(example) == "JSON 14 · YAML 6"
    second = {**example, "stem": "2026-12-06-2", "run": 2, "a": "json", "b": "yaml"}
    assert site.group_id(example) == site.group_id(second)
    page = site.archive({site.group_id(example): [second, example]}, "../", preview=False)
    assert "Rematch 1" in page and "Compare runs" in page
    assert "2026-12-06-2/" in page and "2026-12-06/" in page


def test_partial_footer_and_changed_stimulus_are_detected(tmp_path):
    log = tmp_path / "2026-12-06.json"
    log.write_bytes((ROOT / "runs" / log.name).read_bytes())
    log.with_suffix(".md").write_text("Something.\n\nDecided by the fly: incomplete", encoding="utf-8")
    result = site.load(log)
    assert result["post"] == [] and result["footer"] == []
    result["picture_hashes"] = {"b": "00"}
    with pytest.raises(ValueError, match="differs"):
        build_media(ROOT, tmp_path, [result])


def test_channel_intro_is_destination_locked_and_pinned_once():
    info = {"id": 42, "type": "channel", "username": "other", "description": "FlyCorp. 165,122 neurons. Zero MBAs"}
    writes = []

    def request(token, method, params):
        if method == "getChat":
            return info
        if method == "getMe":
            return {"id": 7}
        if method == "getChatMember":
            return dict(can_post_messages=True, can_edit_messages=True, can_change_info=True)
        assert params["chat_id"] == 42
        writes.append(method)
        if method == "pinChatMessage":
            info["pinned_message"] = {"message_id": params["message_id"], "text": channel.INTRO}
        if method == "setChatDescription":
            info["description"] = params["description"]
        return True

    def send(token, method, body, content_type):
        params = json.loads(body)
        assert params["chat_id"] == 42 and params["text"] == channel.INTRO
        writes.append(method)
        return {"result": {"message_id": 88}}

    def invoke(mode):
        channel.maintain("test", "channel", mode, ask_api=request, send_once=send)

    with pytest.raises(RuntimeError, match="public Dro channel"):
        invoke("publish")
    info["username"] = channel.HANDLE
    invoke("check")
    assert writes == []
    invoke("publish")
    invoke("publish")
    invoke("description")
    invoke("description")
    assert writes == ["sendMessage", "pinChatMessage", "setChatDescription"]
    assert info["description"].endswith(site.ADDRESS)
    info["description"] = "Recently edited"
    with pytest.raises(RuntimeError, match="Preserved"):
        invoke("description")
