"""Measure up to five reviewed suggestions in one Actions run.

Single-pair and batch dispatch both use dro.repeat's original test, with
one graph load. No issue, comment or other public input starts this job.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
from pathlib import Path

from . import repeat
from .drawing import IMAGE_SUFFIXES
from .graph import load


def candidates(question: str, a: str, b: str, batch: str) -> list[tuple[str, str, str]]:
    if batch and any((question, a, b)):
        raise ValueError("Choose either a single question or a JSON batch.")
    rows = json.loads(batch) if batch else [[question, a, b]]
    if not isinstance(rows, list) or not 1 <= len(rows) <= 5:
        raise ValueError("Provide one to five questions.")
    result = []
    for row in rows:
        if not isinstance(row, list) or len(row) != 3 or not all(isinstance(s, str) and s.isprintable() for s in row):
            raise ValueError('Each entry must be ["Question?", "label A", "label B"] in plain text.')
        q, first, second = (s.strip() for s in row)
        if not q or len(q) > 120 or not first or not second or max(len(first), len(second)) > 24:
            raise ValueError("Supply a question (up to 120 characters) and both labels (up to 24 each).")
        if first.casefold() == second.casefold():
            raise ValueError("Use different labels.")
        if any("/" in s or "\\" in s or Path(s).suffix.lower() in IMAGE_SUFFIXES for s in (first, second)):
            raise ValueError("Use plain text labels without image files or paths.")
        result.append((q, first, second))
    return result


def measure(rows: list[tuple[str, str, str]], queue: Path, graph: Path) -> int:
    existing = json.loads(queue.read_text(encoding="utf-8"))
    seen = {frozenset((item["a"], item["b"])) for item in existing}
    network = None
    added = 0
    for question, a, b in rows:
        pair = frozenset((a, b))
        if pair in seen:
            print(f"Already present or measured in this batch: {question}")
            continue
        seen.add(pair)
        if network is None:
            network = load(graph)
        trials = repeat.run(network, a, b, runs=20)
        note = repeat.note(a, b, trials, dt.datetime.now(dt.timezone.utc).date().isoformat())
        print(f"Measured pair: {question} {note}")
        if not repeat.repeats(repeat.summary(trials)):
            print("Skipped. Neither label won 16 of 20 runs.")
        elif repeat.add_to_queue(queue, question, a, b, note):
            print("Added to the queue.")
            added += 1
    return added


def main() -> int:
    try:
        rows = candidates(*(os.environ.get(name, "") for name in ("QUESTION", "OPTION_A", "OPTION_B", "BATCH")))
    except ValueError as error:
        print(f"Invalid input: {error}", file=sys.stderr)
        return 2
    added = measure(rows, Path("questions.json"), Path("data/compiled"))
    print(f"Measured queue additions: {added}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
