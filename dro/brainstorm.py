"""Draft one batch for manual review. No access to publishing or queue writes.

    python -m dro.brainstorm --out drafts/ideas.json

Set OPENAI_API_KEY for one Responses API call. If unset, ANTHROPIC_API_KEY
selects the optional Anthropic SDK. A failed request never calls a second provider.
Read and edit the file before pasting it into the Add a question workflow.
The usual 20-run check still applies to every approved idea.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
from contextlib import closing
from http.client import HTTPSConnection
from pathlib import Path

from .draft import DEFAULT_MODEL, FORBIDDEN
from .question_text import candidates
from .refill import catalog, inventory, normalize, pair


THEMES = (
    "a tiny triumph", "a change of plans", "quiet generosity", "a surprise invitation",
    "a delicious mistake", "a new colleague", "a rainy afternoon", "a first impression",
    "stage fright", "a curious shortcut", "an office tradition", "a shared hobby",
    "an unexpected compliment", "a fruit fly's commute", "a matchbox-sized adventure",
    "sharing the last bite", "the quiet table at a noisy party", "a friendly rivalry",
    "a well-meaning prank", "an office talent show", "choosing a seat on the bus",
    "a lost umbrella", "a new neighbor", "an unplanned detour", "an old photograph",
    "teaching a friend a game", "the final puzzle piece", "an awkward silence",
    "a morning ritual", "a pet with strong opinions", "singing in public",
    "a small reunion", "a borrowed book", "a perfectly timed joke",
    "a message in a bottle", "an improvised picnic", "a kitchen experiment",
    "a handmade gift", "unexpected applause", "a race with a snail",
    "a forgotten birthday", "leading a team", "a shortcut across the desk",
    "a choice of superpowers", "a secret hobby", "a late train",
    "a neighbor's garden", "a shared playlist", "an overpacked suitcase",
    "saying sorry", "finishing a project", "a lucky charm", "a fly at the opera",
    "cheering up a friend", "a weekend with no plans", "an empty dance floor",
    "a spontaneous road trip", "a costume party", "a tiny design decision",
    "a work deadline", "a missed high five", "a teammate's big win",
    "a mysterious envelope", "a new family tradition", "a lucky mistake",
)
BRIEF = """Write original English personality dilemmas for Dro, the fictional
Chief Fruit Officer of FlyCorp. Use dry humor and everyday moments that let a
reader see themselves in either answer. Make both options appealing. Vary which
comes first. Never choose a winner or imply a fly understands the words.

Use only fictional, timeless, all-ages situations. No real people, names, brands,
locations, current events, advice, sensitive subjects, links or personal data."""
INSTRUCTIONS = BRIEF + """
Return only a JSON array with one to five triples of strings. Each triple is a
question followed by its two labels in order. Example of the format only:
[["Your picnic turns into a party. Join in or slip away?", "join in", "slip away"]]

Each question is at most 105 characters. Start the scene with A, An, The, You,
Your, Dro or FlyCorp. Continue in lowercase, using only plain ASCII letters,
spaces, hyphens, apostrophes and commas. End the scene with a period and one
space. Then write the first label with its initial capitalized, the word or,
the second label and a question mark. Each separate label must be lowercase,
one to three words and at most 18 characters, with no punctuation except
internal apostrophes or hyphens."""

OPENAI_BRIEF = BRIEF + """
Return one concrete, relatable situation per theme with two distinct choices.
Give the reader a small decision that reveals something about them. Use
natural English. Prefer a specific detail over a vague description of a theme.
Write just the setup in scene, starting with A, An, The, You, Your, Dro or FlyCorp.
Use 5 to 9 words, under 60 characters, no ending punctuation. Use lowercase
after the first word. For a and b, choose matching, complete phrases that
sound good read aloud as a question. Prefer one or two short words per answer,
lowercase, maximum three words and 18 characters. If too long, pick a simpler
idea. Never cut a word short or leave an unfinished phrase. Avoid 'or' in
labels. Dro adds punctuation. Vary actions, objects and reactions.
Example: {"scene":"You arrive early at a party","a":"help set up","b":"wait outside"}"""

OPENAI_FORMAT = {
    "type": "json_schema", "name": "dro_questions", "strict": True,
    "schema": {
        "type": "object", "additionalProperties": False, "required": ["ideas"],
        "properties": {"ideas": {
            "type": "array", "minItems": 1, "maxItems": 5,
            "items": {
                "type": "object", "additionalProperties": False, "required": ["scene", "a", "b"],
                "properties": {
                    "scene": {"type": "string", "pattern": "^(A|An|The|You|Your|Dro|FlyCorp) [a-z][a-z ,'-]*[a-z]$"},
                    # Check length locally. A hard generation cutoff can truncate a word.
                    "a": {"type": "string", "pattern": "^[a-z][a-z '-]*[a-z]$"},
                    "b": {"type": "string", "pattern": "^[a-z][a-z '-]*[a-z]$"},
                },
            },
        }},
    },
}

# Restrict the entire response, including the scene. The fixed format also
# excludes URLs, markup, mentions, numbers and most proper names. These checks
# are a first pass. A person still reviews every retained question.
SCENE = re.compile(r"(?:A|An|The|You|Your|Dro|FlyCorp) [a-z][a-z ,'-]*[a-z]")
WORD = r"[a-z]+(?:['-][a-z]+)*"
LABEL = re.compile(rf"{WORD}(?: {WORD}){{0,2}}")
UNFINISHED = {"a", "an", "the", "and", "or", "but", "with", "of", "your", "my", "their", "non"}
SENSITIVE = re.compile(
    r"\b(?:politic\w*|president\w*|elect\w*|parliament|vot(?:e|ing)|religio\w*|"
    r"war|army|bomb\w*|attack\w*|weapon\w*|violence|terror\w*|disaster\w*|crime\w*|"
    r"death\w*|dead|kill\w*|suicid\w*|hate|abuse\w*|sex\w*|nude|drug\w*|alcohol|"
    r"vaccin\w*|medic\w*|illness|disease\w*|cancer|surgery|therapy|treatment|"
    r"finance\w*|money|debt\w*|loans?|gambl\w*|courts?|lawyer\w*|laws?|"
    r"password\w*|address\w*|celebrity|headlines?|news|hashtag\w*|https?|www)\b"
)


def review_batch(text: str, root: Path, *, skip_invalid=False) -> list[tuple[str, str, str]]:
    """Reject malformed or inappropriate batches and skip familiar pairs."""
    _, _, _, seen, titles = inventory(root)
    for idea in catalog(root):
        seen.add(idea.key)
        titles.add(normalize(idea.question))

    result = []
    for question, a, b in candidates("", "", "", text):
        scene, _, choice = question.partition(". ")
        key, title = pair(a, b), normalize(question)
        if (
            len(question) > 105 or not SCENE.fullmatch(scene)
            or any(len(s) > 18 or not LABEL.fullmatch(s) or "or" in s.split() for s in (a, b))
            or choice != f"{a.capitalize()} or {b}?" or key[0] == key[1]
            or SENSITIVE.search(question.casefold())
            or any(word in question.casefold() for word in FORBIDDEN)
        ):
            if skip_invalid:
                continue
            raise ValueError("An idea failed review checks.")
        if key not in seen and title not in titles:
            result.append((question, a, b))
            seen.add(key)
            titles.add(title)
    if not result:
        raise ValueError("No new questions in this batch.")
    return result


def theme_prompt(themes=None) -> str:
    """Only the fixed prompt and five local theme names go to the model."""
    subjects = ", ".join(random.sample(THEMES, 5) if themes is None else themes)
    return f"Write one dilemma per theme. Themes: {subjects}."


class RejectedBatch(ValueError):
    """The API completed the request but its suggestions did not pass review checks."""


def assemble_ideas(text: str, root: Path) -> list[tuple[str, str, str]]:
    """Compose the visible question directly from its two validated picture labels."""
    data = json.loads(text)
    if not isinstance(data, dict) or set(data) != {"ideas"}:
        raise ValueError("Expected an ideas object.")
    items = data["ideas"]
    if not isinstance(items, list) or not 1 <= len(items) <= 5:
        raise ValueError("Expected one to five ideas.")
    rows = []
    for item in items:
        if (not isinstance(item, dict) or set(item) != {"scene", "a", "b"}
                or not all(isinstance(s, str) for s in item.values())):
            continue
        scene, a, b = item["scene"], item["a"], item["b"]
        if not SCENE.fullmatch(scene) or not all(LABEL.fullmatch(s) and len(s) <= 18 for s in (a, b)):
            continue
        if any(len(last) == 1 or last in UNFINISHED for last in (a.split()[-1], b.split()[-1])):
            continue
        title = f"{scene}. {a.capitalize()} or {b}?"
        if len(title) <= 105 and a != b:
            rows.append([title, a, b])
    return review_batch(json.dumps(rows), root, skip_invalid=True)


def openai_ideas(key: str, root: Path, *, themes=None) -> list[tuple[str, str, str]]:
    """Make one bounded request to a fixed host, without following redirects."""
    body = json.dumps({
        "model": "gpt-5.4-mini",
        "instructions": OPENAI_BRIEF,
        "text": {"format": OPENAI_FORMAT},
        "input": theme_prompt(themes),
        "max_output_tokens": 1400,
        "reasoning": {"effort": "none"},
        "tools": [],
        "store": False,
    })
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    with closing(HTTPSConnection("api.openai.com", timeout=45)) as connection:
        connection.request("POST", "/v1/responses", body, headers)
        with connection.getresponse() as response:
            if response.status != 200:
                # The error body may echo credentials or untrusted text.
                print(f"OpenAI request failed (HTTP {response.status}).", file=sys.stderr)
                raise ValueError("No API response available.")
            data = response.read(65537)
    if len(data) > 65536:
        raise ValueError("Response too large.")
    reply = json.loads(data)
    if reply.get("status") != "completed" or reply.get("error"):
        raise ValueError("Incomplete response.")
    # Reasoning items can precede the assistant message. Reject tool calls,
    # refusals, multiple messages and partial output, even alongside valid text.
    message, = [item for item in reply["output"] if item.get("type") != "reasoning"]
    if (message.get("type") != "message" or message.get("role") != "assistant"
            or message.get("status") != "completed"):
        raise ValueError("Expected a complete assistant message.")
    content, = message["content"]
    if content.get("type") != "output_text" or not isinstance(content.get("text"), str):
        raise ValueError("Expected one text response.")
    try:
        return assemble_ideas(content["text"], root)
    except ValueError as exc:
        raise RejectedBatch("No usable question batch.") from exc


def brainstorm(client, root: Path) -> list[tuple[str, str, str]]:
    """Draft with the optional Anthropic client."""
    reply = client.messages.create(
        model=os.getenv("DRO_IDEA_MODEL", "").strip() or DEFAULT_MODEL,
        max_tokens=1024,
        system=INSTRUCTIONS,
        messages=[{"role": "user", "content": theme_prompt()}],
    )
    if reply.stop_reason != "end_turn" or len(reply.content) != 1 or reply.content[0].type != "text":
        raise ValueError("Expected one complete text response.")
    return review_batch(reply.content[0].text, root)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write one batch of Dro ideas for manual review.")
    parser.add_argument("--out", type=Path, required=True, help="New .json file for the reviewer")
    out = parser.parse_args(argv).out
    if (out.suffix != ".json" or out.name.casefold() == "questions.json" or out.exists()
            or any(out.resolve().is_relative_to(Path(p).resolve()) for p in ("prompts", "runs"))):
        print("Choose a new JSON file outside the question queue.", file=sys.stderr)
        return 2
    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not openai_key and not os.getenv("ANTHROPIC_API_KEY"):
        print("No API key configured. Skipping optional idea generation.", file=sys.stderr)
        return 2
    try:
        if openai_key:
            rows = openai_ideas(openai_key, Path("."))
        else:
            import anthropic

            client = anthropic.Anthropic(timeout=45.0, max_retries=0)
            rows = brainstorm(client, Path("."))
    except Exception:
        # Exceptions can contain request details or untrusted model text.
        print("No review batch produced. Check API access and response format.", file=sys.stderr)
        return 1
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("x", encoding="utf-8") as file:
            file.write(json.dumps(rows) + "\n")
    except OSError:
        print("Could not save the review file.", file=sys.stderr)
        return 1
    print(f"Drafted {len(rows)} ideas for review. No questions were queued.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
