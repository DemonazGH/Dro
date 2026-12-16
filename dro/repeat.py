"""Does the same pair of options give the same winner again and again?

Runs one pair over many seeds and counts the winners. Two uses:

* Repeatability: two different options. The roadmap asks for the same
  winner in at least 16 of 20 runs.
* Control: the same option on both sides (give it as ``--a`` and ``--b``).
  The two "options" should then win about equally often.

Usage::

    python -m dro.repeat --a yes --b no
    python -m dro.repeat --a yes --b yes
    python -m dro.repeat --a tabs --b spaces --question "Tabs or spaces?" --add-to questions.json

With ``--add-to`` the pair must repeat and the same option must win by at
least five steering spikes in a majority of the 20 screening runs.

This is a measuring tool. It must never be used to pick a seed for a real
decision: the daily run takes its seed from the date and the question.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from collections import Counter
from pathlib import Path

from .decide import decide
from .graph import Graph, load
from .logs import SMALL_MARGIN

# The two trials of a decision use seed + 1 and seed + 2, so seeds are
# spaced out to keep the runs independent of each other.
SEED_STEP = 10
# A pair "repeats" when one option wins at least this share of the runs.
REPEAT_SHARE = 0.8
# Queue admission also checks the size of the winning margin.
TRIALS = 20
MIN_CLEAR_WINS = TRIALS // 2 + 1


def run(graph: Graph, option_a: str, option_b: str, runs: int, base_dir: Path = Path(".")) -> list[dict]:
    """One short record per run."""
    rows = []
    for number in range(1, runs + 1):
        record, _ = decide(graph, "repeat", option_a, option_b, number * SEED_STEP, base_dir=base_dir)
        rows.append(
            {
                "seed": number * SEED_STEP,
                "choice": record["choice"],
                "toward_a": record["steering_spikes_toward"]["a"],
                "toward_b": record["steering_spikes_toward"]["b"],
                "input_a": record["input_rate_hz"]["a"],
                "input_b": record["input_rate_hz"]["b"],
                "by_input": record["choice_by_input_alone"],
            }
        )
    return rows


def summary(rows: list[dict]) -> dict:
    """Count wins and wins outside the noise margin separately for each side."""
    counts = Counter(row["choice"] for row in rows)
    clear = Counter(row["choice"] for row in rows if abs(row["toward_a"] - row["toward_b"]) >= SMALL_MARGIN)
    wins = max(counts.get("a", 0), counts.get("b", 0))
    return {
        "runs": len(rows),
        "a": counts.get("a", 0),
        "b": counts.get("b", 0),
        "undecided": counts.get("undecided", 0),
        "clear_wins_a": clear["a"],
        "clear_wins_b": clear["b"],
        "same_winner_share": wins / len(rows) if rows else 0.0,
        "mean_toward_a": sum(row["toward_a"] for row in rows) / max(len(rows), 1),
        "mean_toward_b": sum(row["toward_b"] for row in rows) / max(len(rows), 1),
    }


def repeats(result: dict) -> bool:
    """Whether one option won often enough to call the pair repeatable."""
    return result["same_winner_share"] >= REPEAT_SHARE


def queue_rejection(result: dict) -> str | None:
    """Apply the editorial rule to the entire screening batch, including ties."""
    if result["runs"] != TRIALS:
        return f"Expected exactly {TRIALS} screening runs."
    if not repeats(result):
        return (
            f"Wins for A and B were {result['a']} and {result['b']}. "
            f"One label must win at least {REPEAT_SHARE:.0%} of the {TRIALS} runs."
        )
    winner = "a" if result["a"] > result["b"] else "b"
    clear = result[f"clear_wins_{winner}"]
    if clear < MIN_CLEAR_WINS:
        return (
            f"The winner led by at least {SMALL_MARGIN} spikes in {clear} of {TRIALS} runs. "
            f"At least {MIN_CLEAR_WINS} such wins are required."
        )
    return None


def note(option_a: str, option_b: str, rows: list[dict], date: str) -> str:
    """What was measured, for the question queue and the logs."""
    result = summary(rows)
    first = result["a"] >= result["b"]
    winner, loser = (option_a, option_b) if first else (option_b, option_a)
    side, other = ("a", "b") if first else ("b", "a")
    wins, clear = result[side], result[f"clear_wins_{side}"]
    won, lost = result[f"mean_toward_{side}"], result[f"mean_toward_{other}"]
    text = (
        f"Measured on {date} with python -m dro.repeat: {winner} won {wins} of {len(rows)} runs, "
        f"{won:.1f} steering spikes against {lost:.1f} on average. "
        f"{winner} led by at least {SMALL_MARGIN} spikes in {clear} of {len(rows)} runs."
    )
    by_input = rows[0]["by_input"]
    rate = {option_a: rows[0]["input_a"], option_b: rows[0]["input_b"]}
    if by_input == "tie":
        text += f" The two pictures have the same contrast ({rate[winner]} Hz of input each)."
    elif by_input == side:
        text += f" {winner} is also the picture with more contrast ({rate[winner]} Hz of input against {rate[loser]} Hz)."
    else:
        text += f" {loser} is the picture with more contrast ({rate[loser]} Hz of input against {rate[winner]} Hz)."
    return text


def add_to_queue(queue: Path, question: str, option_a: str, option_b: str, rows: list[dict], date: str) -> bool:
    """Append a screened pair once. Derive the note from the same measurements."""
    reason = queue_rejection(summary(rows))
    if reason:
        print(f"Skipped {question} {reason}")
        return False
    measured = note(option_a, option_b, rows, date)
    print(f"Measured pair: {question} {measured}")
    entries = json.loads(queue.read_text(encoding="utf-8")) if queue.exists() else []
    if any({entry["a"], entry["b"]} == {option_a, option_b} for entry in entries):
        print(f"Skipped. {queue} already holds this pair.")
        return False
    entries.append({"question": question, "a": option_a, "b": option_b, "repeatability": measured})
    queue.write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Repeat one pair of options over many seeds.")
    parser.add_argument("--a", required=True)
    parser.add_argument("--b", required=True)
    parser.add_argument("--graph", type=Path, default=Path("data/compiled"))
    parser.add_argument("--runs", type=int, default=TRIALS)
    parser.add_argument("--question", help="the question to store with --add-to")
    parser.add_argument("--add-to", type=Path, help="question queue to append the pair to if it passes screening")
    args = parser.parse_args(argv)
    if args.add_to and not args.question:
        parser.error("--add-to needs --question")
    if args.add_to and args.runs != TRIALS:
        parser.error(f"--add-to requires exactly {TRIALS} runs")
    if args.runs < 1:
        parser.error("--runs must be positive")

    rows = run(load(args.graph), args.a, args.b, args.runs)
    for row in rows:
        print(f"seed {row['seed']:>4}: {row['choice']:<9}  a {row['toward_a']:>4}  b {row['toward_b']:>4}")
    result = summary(rows)
    print(
        f"a won {result['a']}, b won {result['b']}, undecided {result['undecided']} "
        f"of {len(rows)}; mean steering spikes a {result['mean_toward_a']:.1f}, "
        f"b {result['mean_toward_b']:.1f}"
    )
    date = dt.datetime.now(dt.timezone.utc).date().isoformat()
    if args.add_to:
        if add_to_queue(args.add_to, args.question, args.a, args.b, rows, date):
            print(f"added to {args.add_to}")
    else:
        print(note(args.a, args.b, rows, date))
    return 0


if __name__ == "__main__":
    sys.exit(main())
