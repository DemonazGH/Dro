"""Prepare up to ten review batches. This entry point has no publishing access."""

from __future__ import annotations

import json
import os
import random
import sys
from pathlib import Path

from .brainstorm import THEMES, RejectedBatch, openai_ideas
from .refill import normalize, pair


def draft(root: Path, key: str, batches: int) -> list:
    if not key or not 1 <= batches <= 10:
        raise ValueError("Expected a key and one to ten batches.")
    themes = random.sample(THEMES, batches * 5)
    seen, titles, result = set(), set(), []
    for start in range(0, len(themes), 5):
        try:
            batch = openai_ideas(key, root, themes=themes[start:start + 5])
        except RejectedBatch:
            # Never resubmit the same themes. Transport and API errors stop the job.
            continue
        for q, a, b in batch:
            option_key, title = pair(a, b), normalize(q)
            if option_key in seen or title in titles:
                continue
            seen.add(option_key)
            titles.add(title)
            result.append((q, a, b))
    return result


def main() -> int:
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        print("The Dro environment has no OpenAI key.", file=sys.stderr)
        return 2
    try:
        rows = draft(Path("."), key, int(os.environ.get("DRO_BATCHES", "1")))
    except Exception:
        # Never log HTTP bodies, provider messages or exception arguments.
        print("Could not complete the OpenAI requests. No queue changes.", file=sys.stderr)
        return 1
    if not rows:
        print("No new questions passed validation. No queue changes.", file=sys.stderr)
        return 1

    out = Path("drafts/openai")
    out.mkdir(parents=True, exist_ok=False)
    report = [f"## {len(rows)} new Dro drafts", "",
              "Review each question. Copy only approved rows as a JSON array into the **batch** field in "
              "[Add a question](https://github.com/DemonazGH/Dro/actions/workflows/add-question.yml). "
              "Nothing has been measured, queued or posted.", ""]
    for start in range(0, len(rows), 5):
        batch = rows[start:start + 5]
        number = start // 5 + 1
        data = json.dumps(batch)
        (out / f"batch-{number:02d}.json").write_text(data + "\n", encoding="utf-8")
        report.extend([f"### Batch {number}", ""])
        report.extend(f"- {q}" for q, _, _ in batch)
        report.extend(["", "```json", data, "```", ""])
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(summary).open("a", encoding="utf-8") as file:
            file.write("\n".join(report))
    print(f"Drafted {len(rows)} questions for review. No questions were queued.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
