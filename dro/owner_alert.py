"""Private operational alerts for the owner of the verified Dro channel."""

from __future__ import annotations

import json
import os
import sys

from . import telegram
from .channel import HANDLE
from .delivery import permalink
from .pages import CHANNEL, REPOSITORY


def private_chat(token: str, channel: str) -> int:
    """Resolve the current owner without reading the bot inbox or storing a user ID."""
    info = telegram.ask(token, "getChat", {"chat_id": channel})
    if (info["type"] != "channel" or info["username"].lower() != HANDLE
            or CHANNEL != f"https://t.me/{HANDLE}" or type(info["id"]) is not int or info["id"] >= 0):
        raise ValueError("Unverified channel")
    members = telegram.ask(token, "getChatAdministrators", {"chat_id": info["id"]})
    owners = [member["user"] for member in members if member["status"] == "creator"]
    if len(owners) != 1 or owners[0]["is_bot"] is not False:
        raise ValueError("No unique human owner")
    user_id = owners[0]["id"]
    if type(user_id) is not int or user_id <= 0:
        raise ValueError("Invalid owner")
    chat = telegram.ask(token, "getChat", {"chat_id": user_id})
    if chat["type"] != "private" or chat["id"] != user_id:
        raise ValueError("Private chat unavailable")
    return user_id


def alert_text(stem: str, site_result: str, run_id: str) -> str:
    permalink(stem)  # Only valid decision identifiers may enter the message.
    if not run_id.isascii() or not run_id.isdigit() or site_result not in ("failure", "success"):
        raise ValueError("Invalid workflow context")
    reason = (
        "GitHub Pages deployment failed. Restore the page before sending the post."
        if site_result == "failure" else
        "Telegram delivery is unconfirmed. The post may already be in the channel."
    )
    return (
        f"Dro | Check delivery for {stem}\n{reason}\n\n"
        f"Check @{HANDLE} before retrying. If the post is missing, use "
        f'"Send the latest post again" with {stem}.\n\n'
        f"{REPOSITORY}/actions/runs/{run_id}\n"
        f"{REPOSITORY}/blob/main/docs/PUBLISHING.md#recover-a-missing-post"
    )


def main() -> int:
    stage = "configuration"
    try:
        token, channel = os.environ["TELEGRAM_BOT_TOKEN"], os.environ["TELEGRAM_CHAT_ID"]
        mode = os.environ["ALERT_MODE"]
        if not token or not channel or mode not in ("verify", "test", "alert"):
            raise ValueError("Missing or invalid configuration")
        if mode == "alert":
            text = alert_text(os.environ["STEM"], os.environ["SITE_RESULT"], os.environ["GITHUB_RUN_ID"])
        elif mode == "test":
            text = "Dro | Test notification\nPrivate delivery alerts are enabled. No action needed."

        stage = "owner and private chat verification"
        chat_id = private_chat(token, channel)
        if mode == "verify":
            print("Private chat verified. No message sent.")
            return 0

        # A lost response can mean a successful send. Never replay it blindly.
        stage = "private delivery"
        payload = {"chat_id": chat_id, "text": text, "link_preview_options": {"is_disabled": True}}
        reply = telegram.call_once(token, "sendMessage", json.dumps(payload).encode(), "application/json")
        message = reply["result"]
        if (message["chat"]["type"] != "private" or message["chat"]["id"] != chat_id
                or not message["message_id"]):
            raise ValueError("Unconfirmed delivery")
        print("Telegram accepted one private message.")
        return 0
    except Exception:
        # The Actions log is public. API errors can include private chat details.
        print(f"Owner alert failed during {stage}.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
