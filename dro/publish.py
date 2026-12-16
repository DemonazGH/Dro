"""Send a finished post to the channels the owner has switched on.

Usage::

    python -m dro.publish runs/2026-11-13.md
    python -m dro.publish                      # the newest post in runs/

A channel is switched on by giving it credentials in the environment; in
GitHub Actions these come from repository secrets. Without credentials
nothing is sent and the command says so.

Telegram: ``TELEGRAM_BOT_TOKEN`` (from @BotFather) and ``TELEGRAM_CHAT_ID``
(a channel name such as ``@flycorp``, or a numeric chat id). The bot must be
an administrator of the channel.

Each post keeps its footer and verified link, with a button for the demo.
Editor notes remain in the repository. The workflow adds --once to guard against replays.
"""

from __future__ import annotations

import argparse
import os
import sys
import urllib.request
from pathlib import Path

from .daily import scheduled_day
from .delivery import Receipt, permalink, wait_for_page
from .logs import log_order, split_post
from .pages import ADDRESS
from .telegram import (  # noqa: F401 (multipart is re-exported)
    CAPTION_LIMIT,
    TelegramError,
    multipart,
    send_message,
    send_photo,
)


def send_telegram(
    text: str, photo: Path | None, token: str, chat: str, opener=urllib.request.urlopen
) -> list[str]:
    """Send the post to a Telegram chat. Returns the API methods that were called."""
    demo = {"inline_keyboard": [[{"text": "Try the interactive demo", "url": f"{ADDRESS}interactive/?lang=en"}]]}
    called = []
    if photo is not None:
        fits = len(text) <= CAPTION_LIMIT
        send_photo(token, chat, photo.name, photo.read_bytes(), text if fits else None, opener,
                   reply_markup=demo if fits else None)
        called.append("sendPhoto")
        if fits:
            return called
    send_message(token, chat, text, opener, reply_markup=demo)
    called.append("sendMessage")
    return called


def hint(error: Exception) -> str:
    """What the owner can do about a failed delivery."""
    if isinstance(error, TelegramError) and error.passing:
        return (
            "The fault was on Telegram's side or on the way to it, and it lasted through every attempt. "
            'Check Telegram first. If the post is missing, use "Send the latest post again" with its run date.'
        )
    return (
        "Check that TELEGRAM_CHAT_ID names the channel (@its_name, or a numeric id that starts "
        "with -100), not the bot, and that the bot is an administrator of that channel."
    )


def linked_post(draft: Path) -> str:
    """Keep the original disclosure intact, with the permalink just above it."""
    body, footer = split_post(draft.read_text(encoding="utf-8"))
    return f"{body}\n\nSee both pictures and challenge a friend\n{permalink(draft.stem)}\n\n{footer}"


def deliver(draft: Path, token: str, chat: str, *, once: bool, retry: bool, scheduled: bool = False) -> None:
    def check_time() -> None:
        if scheduled and scheduled_day() != draft.stem[:10]:
            raise RuntimeError("Outside the scheduled UTC day. Check the channel before manual recovery.")

    def open_request(request, timeout):
        # A receipt write or a Telegram retry delay can cross midnight.
        check_time()
        return urllib.request.urlopen(request, timeout=timeout)

    text = linked_post(draft)
    receipt = Receipt(draft) if once else None
    if receipt and not receipt.ready(retry):
        print(f"telegram: {draft.stem} already sent")
        return
    wait_for_page(draft.stem)
    check_time()
    photo = draft.with_suffix(".png")
    # Keep the whole disclosure and link in a single API call. A long caption
    # otherwise risks sending a photo alone if the second call fails.
    attach = photo.is_file() and len(text.encode("utf-16-le")) // 2 <= CAPTION_LIMIT
    if receipt:
        receipt.mark("pending")
    try:
        called = send_telegram(text, photo if attach else None, token, chat, open_request)
    except (RuntimeError, ValueError, OSError):
        if receipt:
            receipt.mark("failure")
        raise
    if receipt:
        receipt.mark("success")
    print(f"telegram: sent ({', '.join(called)})")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Send a post to the channels that are switched on.")
    parser.add_argument("draft", nargs="?", type=Path, help="a post written by python -m dro.draft")
    parser.add_argument("--runs", type=Path, default=Path("runs"), help="where to look for the newest post")
    parser.add_argument("--stem", help="exact run date including any numeric suffix, e.g. 2026-11-12-4")
    parser.add_argument("--once", action="store_true", help="check and record delivery on GitHub in the serialized job")
    parser.add_argument("--retry", action="store_true", help="operator checked a previous attempt did not arrive")
    parser.add_argument("--scheduled", action="store_true", help="only start delivery on the run date from 06:00 UTC")
    args = parser.parse_args(argv)

    draft = args.draft
    if args.stem:
        if draft:
            parser.error("use either --stem or a draft path")
        try:
            permalink(args.stem)
        except ValueError as error:
            parser.error(str(error))
        draft = args.runs / f"{args.stem}.md"
    if draft is None:
        posts = [path for path in args.runs.glob("*.md") if log_order(path)[0]]
        if not posts:
            print(f"no posts in {args.runs}", file=sys.stderr)
            return 1
        draft = max(posts, key=log_order)
    print(f"post: {draft}")
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not (token and chat):
        print("telegram: not switched on (TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are not both set)")
        return 0
    try:
        deliver(draft, token, chat, once=args.once, retry=args.retry, scheduled=args.scheduled)
    except TelegramError as error:
        print(f"telegram: failed. {error}", file=sys.stderr)
        print(hint(error), file=sys.stderr)
        return 1
    except (RuntimeError, ValueError, OSError) as error:
        print(f"telegram: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
