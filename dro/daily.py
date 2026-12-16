"""UTC schedule for the daily workflow. Standard library only."""

from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

from .logs import run_logs


def scheduled_day(now: dt.datetime | None = None) -> str:
    """A delayed schedule must not open the next day just after midnight."""
    utc = (now or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc)
    return utc.date().isoformat() if utc.hour >= 6 else ""


def pending_day(runs: Path, now: dt.datetime | None = None) -> str:
    day = scheduled_day(now)
    if not day:
        print("Before 06:00 UTC. Leave today's question for a later attempt.", file=sys.stderr)
        return ""
    if any(log.stem.startswith(day) for log in run_logs(runs)):
        print("Today's question was already asked.", file=sys.stderr)
        return ""
    return day


if __name__ == "__main__":
    if sys.argv[1:] != ["check"]:
        sys.exit("Expected check")
    print(f"day={pending_day(Path('runs'))}")
