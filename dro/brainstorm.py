"""Draft one batch for manual review. No access to publishing or queue writes.

    python -m dro.brainstorm --out drafts/ideas.json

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
from pathlib import Path

from .add_questions import candidates
from .draft import DEFAULT_MODEL, FORBIDDEN
from .refill import catalog, inventory, normalize, pair


THEMES = (
    "a tiny triumph", "a change of plans", "quiet generosity", "a surprise invitation",
    "a delicious mistake", "a new colleague", "a rainy afternoon", "a first impression",
    "stage fright", "a curious shortcut", "an office tradition", "a shared hobby",
    "an unexpected compliment", "a fruit fly's commute", "a matchbox-sized adventure",
)
INSTRUCTIONS = """Write original English personality dilemmas for Dro, the fictional
Chief Fruit Officer of FlyCorp. Use dry humor and everyday moments that let a
reader see themselves in either answer. Make both options appealing. Vary which
comes first. Never choose a winner or imply a fly understands the words.

Use only fictional, timeless, all-ages situations. No real people, names, brands,
locations, current events, advice, sensitive subjects, links or personal data.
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

# Restrict the entire response, including the scene. The fixed format also
# excludes URLs, markup, mentions, numbers and most proper names. These checks
# are a first pass. A person still reviews every retained question.
SCENE = re.compile(r"(?:A|An|The|You|Your|Dro|FlyCorp) [a-z][a-z ,'-]*[a-z]")
WORD = r"[a-z]+(?:['-][a-z]+)*"
LABEL = re.compile(rf"{WORD}(?: {WORD}){{0,2}}")
SENSITIVE = re.compile(
    r"\b(?:politic\w*|president\w*|elect\w*|parliament|vot(?:e|ing)|religio\w*|"
    r"war|army|bomb\w*|attack\w*|weapon\w*|violence|terror\w*|disaster\w*|crime\w*|"
    r"death\w*|dead|kill\w*|suicid\w*|hate|abuse\w*|sex\w*|nude|drug\w*|alcohol|"
    r"vaccin\w*|medic\w*|illness|disease\w*|cancer|surgery|therapy|treatment|"
    r"finance\w*|money|debt\w*|loans?|gambl\w*|courts?|lawyer\w*|laws?|"
    r"password\w*|address\w*|celebrity|headlines?|news|hashtag\w*|https?|www)\b"
)


def review_batch(text: str, root: Path) -> list[tuple[str, str, str]]:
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
            raise ValueError("An idea failed review checks.")
        if key not in seen and title not in titles:
            result.append((question, a, b))
            seen.add(key)
            titles.add(title)
    if not result:
        raise ValueError("No new questions in this batch.")
    return result


def brainstorm(client, root: Path) -> list[tuple[str, str, str]]:
    """Only the fixed prompt and five local theme names go to the model."""
    subjects = ", ".join(random.sample(THEMES, 5))
    reply = client.messages.create(
        model=os.getenv("DRO_IDEA_MODEL", "").strip() or DEFAULT_MODEL,
        max_tokens=1024,
        system=INSTRUCTIONS,
        messages=[{"role": "user", "content": f"Write one dilemma per theme. Themes: {subjects}."}],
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
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("No API key configured. Skipping optional idea generation.", file=sys.stderr)
        return 2
    try:
        import anthropic

        client = anthropic.Anthropic(timeout=45.0, max_retries=0)
        rows = brainstorm(client, Path("."))
    except Exception:
        # SDK exceptions can contain request details or untrusted model text.
        print("No review batch produced. Check the optional SDK, API access and response format.", file=sys.stderr)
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
