"""Verify deployed decisions and track Telegram delivery without writing to main."""

from __future__ import annotations

import datetime as dt
import http.client
import re
import subprocess
import time
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

from .pages import ADDRESS


def permalink(stem: str) -> str:
    """Only permit the run identifiers produced by dro.decide."""
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(?:-(?:[2-9]|[1-9][0-9]+))?", stem):
        raise ValueError("Expected a run date, optionally followed by its run number.")
    dt.date.fromisoformat(stem[:10])
    return f"{ADDRESS}decisions/{stem}/"


class _Page(HTMLParser):
    run = None

    def handle_starttag(self, tag, attrs):
        if tag == "meta" and dict(attrs).get("name") == "dro-run":
            self.run = dict(attrs).get("content")


def wait_for_page(stem: str, *, opener=urllib.request.urlopen, sleep=time.sleep) -> None:
    """Pages may still be serving an older response after deployment succeeds."""
    url = permalink(stem)
    request = urllib.request.Request(url, headers={"Cache-Control": "no-cache"})
    for delay in (0, 5, 10, 20, 40, 60):
        if delay:
            sleep(delay)
        try:
            with opener(request, timeout=15) as response:
                page = _Page()
                page.feed(response.read(256 * 1024).decode("utf-8", errors="replace"))
                if response.status == 200 and response.geturl() == url and page.run == stem:
                    return
        except (OSError, http.client.HTTPException):
            continue
    raise RuntimeError(f"Could not verify {url}. Check the Site deployment before retrying.")


def _read(*command: str) -> str:
    # Neither the repository token nor Telegram credentials appear in arguments.
    try:
        return subprocess.check_output(command, text=True, timeout=45, stderr=subprocess.PIPE).strip()
    except (OSError, subprocess.SubprocessError) as error:
        raise RuntimeError(
            f"{command[0]} could not check or record delivery. Check the run and its permissions."
        ) from error


class Receipt:
    """One status context per stem on the commit introducing the JSON file.

    The publish workflow serializes senders. Write pending *before* Telegram,
    so a cancelled runner or a failed success write requires a human check.
    """

    def __init__(self, draft: Path):
        permalink(draft.stem)
        self.context = f"dro/telegram/{draft.stem}"
        self.sha = _read(
            "git", "log", "-1", "--format=%H", "--diff-filter=A", "--", str(draft.with_suffix(".json"))
        )
        if not re.fullmatch(r"[0-9a-f]{40}", self.sha):
            raise RuntimeError("Run commit missing. Publication needs the full history of main.")

    def ready(self, retry: bool) -> bool:
        # List commit statuses newest first. Even a failed status lookup is
        # fatal, since we cannot safely assume that a missing reply means new.
        states = _read(
            "gh", "api", "--paginate", f"repos/{{owner}}/{{repo}}/commits/{self.sha}/statuses?per_page=100",
            "--jq", f'.[] | select(.context == "{self.context}") | .state',
        ).splitlines()
        if "success" in states:
            return False
        if states and not retry:
            raise RuntimeError("Delivery was attempted. Check Telegram before using the manual recovery workflow.")
        return True

    def mark(self, state: str) -> None:
        description = {
            "pending": "Telegram delivery started",
            "failure": "Check the Telegram channel before retrying",
            "success": "Telegram accepted the post",
        }[state]
        _read(
            "gh", "api", f"repos/{{owner}}/{{repo}}/statuses/{self.sha}", "--silent",
            "-f", f"state={state}", "-f", f"context={self.context}", "-f", f"description={description}",
        )
