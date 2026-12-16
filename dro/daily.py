"""UTC schedule and owner alerts for the daily workflow. Standard library only."""

from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path

from .delivery import permalink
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


def alert_owner(stem: str) -> None:
    """One open issue per committed decision, even if a failed job is rerun."""
    permalink(stem)  # Reject anything except a valid run identifier.
    repo = os.environ["GITHUB_REPOSITORY"]
    owner = os.environ["GITHUB_REPOSITORY_OWNER"]
    base = f'{os.environ["GITHUB_SERVER_URL"]}/{repo}'
    run = f'{base}/actions/runs/{os.environ["GITHUB_RUN_ID"]}'
    issues = f"repos/{repo}/issues"
    title = f"Check Dro delivery for {stem}"
    titles = subprocess.check_output(
        ["gh", "api", f"{issues}?state=open&creator=github-actions%5Bbot%5D&per_page=100",
         "--paginate", "--jq", ".[] | select(.pull_request == null) | .title"],
        text=True,
    )
    if title in titles.splitlines():
        print("An open delivery issue already exists for this decision.")
        return
    body = (
        f"[Daily workflow]({run}) could not confirm publication of `{stem}`.\n\n"
        "Check Pages and the Telegram channel first. The post may already be there. "
        "If it is missing, follow the [recovery steps]"
        f"({base}/blob/main/docs/PUBLISHING.md#recover-a-missing-post) "
        f"with the exact run identifier `{stem}`. Do not run Dro decides again."
    )
    subprocess.run(
        ["gh", "api", issues, "--method", "POST", "--input", "-", "--jq", ".html_url"],
        input=json.dumps({"title": title, "body": body, "assignees": [owner]}),
        text=True,
        check=True,
    )


if __name__ == "__main__":
    if sys.argv[1:] == ["check"]:
        print(f"day={pending_day(Path('runs'))}")
    elif sys.argv[1:] == ["alert"]:
        alert_owner(os.environ["STEM"])
    else:
        sys.exit("Expected check or alert")
