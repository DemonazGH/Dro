"""Replenish Dro's reviewed question queue without asking today's question.

Planning is cheap and uses only the standard library. The workers measure
the exact agreed labels. Only the final job can update the queue.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import re
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import NamedTuple

from . import topics
from .logs import run_logs

LOW, TARGET = 30, 38
GROUP_SIZE, MAX_GROUPS = 4, 6
HISTORY = Path("prompts/screened.json")
QUEUE = Path("questions.json")
SPOT = "spotlight/"


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def normalize(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.casefold()))


def pair(a: str, b: str) -> tuple[str, str]:
    return tuple(sorted((normalize(a), normalize(b))))


class Idea(NamedTuple):
    category: str
    question: str
    a: str
    b: str

    @property
    def key(self):
        return pair(self.a, self.b)


def catalog(root: Path) -> list[Idea]:
    """Only these reviewed files may supply question text to the automatic job."""
    ideas = []
    seen, titles = set(), set()
    for book in ("people", "culture", "flylife", "spotlight"):
        for name, entries in read(root / "prompts" / f"{book}.json").items():
            if not re.fullmatch(r"[a-z_]+", name):
                raise ValueError(f"Unexpected category {name}")
            category = SPOT + name if book == "spotlight" else name
            for title, a, b in entries:
                idea = Idea(category, title, a, b)
                if not (title.isascii() and title.isprintable() and title.endswith("?") and len(title) <= 105
                        and not any(s in title for s in ("[", "]", "<", ">", "://", "@", "`"))
                        and all(re.fullmatch(r"[a-z][a-z '-]{0,17}", s) and len(s.split()) <= 3 for s in (a, b))
                        and normalize(a) != normalize(b)):
                    raise ValueError(f"Invalid prompt in {book}: {title}")
                if idea.key in seen or normalize(title) in titles:
                    raise ValueError(f"Repeated prompt: {title}")
                seen.add(idea.key)
                titles.add(normalize(title))
                ideas.append(idea)
    return ideas


def inventory(root: Path):
    queue = read(root / QUEUE)
    history = read(root / HISTORY) if (root / HISTORY).exists() else []
    logs = [read(log) for log in run_logs(root / "runs")]
    played = {pair(**log["options"]) for log in logs}
    waiting = [q for q in queue if pair(q["a"], q["b"]) not in played]
    taken = played | {pair(q["a"], q["b"]) for q in queue + history}
    titles = {normalize(q["question"]) for q in queue + history + logs}
    return queue, history, waiting, taken, titles


def topical_slot(waiting: list, history: list, date: dt.date) -> bool:
    if any(q.get("category", "").startswith(SPOT) for q in waiting):
        return False
    last = next((h for h in reversed(history) if h["category"].startswith(SPOT)), None)
    return not last or (date - dt.date.fromisoformat(last["date"])).days >= 7


def propose(root: Path, now: dt.datetime, *, news=True, force=False) -> list[Idea]:
    queue, history, waiting, taken, titles = inventory(root)
    size = len(waiting)
    print(f"{size} unused questions. Target {TARGET}.")
    weekly = not history or (now.date() - dt.date.fromisoformat(history[-1]["date"])).days >= 7
    if size >= TARGET or (size >= LOW and not weekly and not force):
        return []

    pool = [i for i in catalog(root) if i.key not in taken and normalize(i.question) not in titles]
    print(f"{len(pool)} untested ideas remain.")
    if not pool:
        raise ValueError("The reviewed question bank needs new pairs.")
    # Allow for pairs failing screening. Bound every run even
    # for a fresh checkout. Retain all qualifying pairs, including extras.
    deficit = TARGET - size
    limit = min(MAX_GROUPS * GROUP_SIZE, deficit + (deficit + 3) // 4)
    result = []
    if news and topical_slot(waiting, history, now.date()):
        ranked = topics.trending(now)
        print("Recent broad tags:", ", ".join(ranked) or "none")
        for tag in ranked:
            match = next((i for i in pool if i.category == SPOT + tag), None)
            if match:
                result.append(match)
                break

    # Prefer underrepresented categories. Alternate which label is shorter
    # before screening. Never use a winner or a daily seed to order the queue.
    counts = Counter(q.get("category") for q in queue)
    last = waiting[-1].get("category") if waiting else None
    regular = [idea for idea in pool if not idea.category.startswith(SPOT)]
    while regular and len(result) < limit:
        shorter_first = (len(history) + len(result)) % 2 == 0
        idea = min(regular, key=lambda i: (
            i.category == last, counts[i.category],
            (len(i.a) < len(i.b)) != shorter_first if len(i.a) != len(i.b) else 1,
        ))
        result.append(idea)
        counts[idea.category] += 1
        last = idea.category
        regular.remove(idea)
    if not result:
        raise ValueError("Add more evergreen personality questions to prompts/.")
    return result


def measure(idea: Idea) -> list[dict]:
    from . import repeat
    from .graph import load

    return repeat.run(load(Path("data/compiled")), idea.a, idea.b, repeat.TRIALS)


def check_rows(rows: list[dict]) -> None:
    """Reject partial, duplicated, mislabelled or out-of-order results."""
    from .repeat import SEED_STEP, TRIALS

    if len(rows) != TRIALS:
        raise ValueError(f"Expected exactly {TRIALS} screening decisions.")
    for number, row in enumerate(rows, 1):
        a, b = row["toward_a"], row["toward_b"]
        expected = "undecided" if a == b else "a" if a > b else "b"
        x, y = row["input_a"], row["input_b"]
        if not all(type(v) in (float, int) and math.isfinite(v) and v >= 0 for v in (x, y)):
            raise ValueError("Invalid input rates.")
        expected_input = "tie" if x == y else "a" if x > y else "b"
        if (row["seed"] != number * SEED_STEP or row["choice"] != expected
                or not all(type(v) is int and v >= 0 for v in (a, b))
                or row["by_input"] != expected_input
                or any(row[k] != rows[0][k] for k in ("input_a", "input_b", "by_input"))):
            raise ValueError("Inconsistent screening results.")


def apply(root: Path, results: list, date: dt.date) -> int:
    from . import repeat

    queue, history, waiting, taken, titles = inventory(root)
    allowed = set(catalog(root))
    added = 0
    for raw, rows in results:
        idea = Idea(*raw)
        if idea not in allowed:
            raise ValueError("Question is missing from the reviewed bank on main.")
        check_rows(rows)
        if idea.key in taken or normalize(idea.question) in titles:
            continue  # Another writer may already have added this pair.
        if idea.category.startswith(SPOT) and not topical_slot(waiting, history, date):
            continue
        taken.add(idea.key)
        titles.add(normalize(idea.question))
        stats = repeat.summary(rows)
        reason = repeat.queue_rejection(stats)
        record = dict(idea._asdict())
        history.append(dict(record, date=date.isoformat(), wins_a=stats["a"], wins_b=stats["b"],
                            ties=stats["undecided"], clear_wins_a=stats["clear_wins_a"],
                            clear_wins_b=stats["clear_wins_b"], accepted=reason is None))
        if reason:
            print("Skipped", idea.question, reason)
            continue
        record["repeatability"] = repeat.note(idea.a, idea.b, rows, date.isoformat())
        print("Queued", idea.question, record["repeatability"])
        if idea.category.startswith(SPOT) and waiting:
            # The site has already announced the next question. Keep it.
            queue.insert(queue.index(waiting[0]) + 1, record)
        else:
            queue.append(record)
        added += 1
    if results and history:
        write(root / HISTORY, history)
    if added:
        write(root / QUEUE, queue)
    print(f"Added {added}. {len(waiting) + added} unused questions.")
    return added


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=("plan", "measure", "apply"), nargs="?", default="plan")
    parser.add_argument("--offline", action="store_true", help="skip the RSS topic check")
    parser.add_argument("--force", action="store_true", help="plan now even if seven days have not passed")
    parser.add_argument("--out", type=Path, default=Path("data/refill"))
    args = parser.parse_args(argv)
    now = dt.datetime.now(dt.timezone.utc)
    if args.step == "plan":
        batch = propose(Path("."), now, news=not args.offline, force=args.force)
        for idea in batch:
            print(f"{idea.category} | {idea.question} [{idea.a} / {idea.b}]")
        groups = [batch[i:i + GROUP_SIZE] for i in range(0, len(batch), GROUP_SIZE)]
        if "GITHUB_OUTPUT" in os.environ:
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as fh:
                print("groups=" + json.dumps(list(range(len(groups)))), file=fh)
                print("plan=" + json.dumps(groups), file=fh)
        return

    groups = json.loads(os.environ["REFILL_PLAN"])
    if args.step == "measure":
        index = int(os.environ["GROUP"])
        ideas = [Idea(*row) for row in groups[index]]
        if not 1 <= len(ideas) <= GROUP_SIZE or not set(ideas) <= set(catalog(Path("."))):
            raise ValueError("Invalid group of ideas")
        with ProcessPoolExecutor(max_workers=len(ideas)) as workers:
            data = list(zip(ideas, workers.map(measure, ideas)))
        write(args.out / f"group-{index}.json", data)
    else:
        results = []
        for index, planned in enumerate(groups):
            data = read(args.out / f"group-{index}.json")
            if [entry[0] for entry in data] != planned:
                raise ValueError("Results do not match the planned group.")
            results.extend(data)
        apply(Path("."), results, now.date())


if __name__ == "__main__":
    main()
