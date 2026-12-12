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
from .graph import load
from .question_text import candidates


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
