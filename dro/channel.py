"""Maintain the public Dro introduction through an explicit manual dispatch."""

from __future__ import annotations

import json
import os

from .pages import ADDRESS, CHANNEL, REPOSITORY
from .telegram import TelegramError, ask, call_once

INTRO = f"""Meet Dro, Chief Fruit Officer at FlyCorp.

165,122 simulated neurons. Zero MBAs. One decision a day.

Which way will Dro turn? Pick one of two pictures before you reveal the result. The picture with more contrast usually wins. Can you beat that rule?

Play today’s question
{ADDRESS}

Try past decisions
{ADDRESS}archive/

Suggest two options
{REPOSITORY}/issues/new?template=suggest-question.yml

Dro is a simulation based on a fruit fly’s wiring diagram. It can’t read or give advice. People choose the questions. Code draws the pictures, translates contrast into input and counts steering spikes. The model supplies the spikes. The words come from us."""
HANDLE = "dro_flycorp"


def maintain(token: str, chat: str, mode: str, *, ask_api=ask, send_once=call_once) -> None:
    """Never infer the destination from the workflow caller or resend on pin errors."""
    if mode not in ("check", "publish", "description"):
        raise ValueError("Unsupported channel operation")
    info = ask_api(token, "getChat", {"chat_id": chat})
    if info.get("type") != "channel" or info.get("username", "").lower() != HANDLE or CHANNEL != f"https://t.me/{HANDLE}":
        raise RuntimeError("The configured chat is not the public Dro channel.")
    dest = {"chat_id": info["id"]}
    me = ask_api(token, "getMe", {})
    rights = ask_api(token, "getChatMember", {**dest, "user_id": me["id"]})
    can_pin = bool(rights.get("can_edit_messages"))
    can_edit = bool(rights.get("can_change_info"))
    print(f"Dro channel verified. Pin enabled: {can_pin}. Description enabled: {can_edit}.")
    if mode == "check":
        return
    if mode == "description":
        current = info.get("description", "")
        if ADDRESS in current:
            print("Website is already linked.")
            return
        if not can_edit or current != "FlyCorp. 165,122 neurons. Zero MBAs":
            raise RuntimeError("Existing description changed or the bot cannot edit it. Preserved as-is.")
        new = f"{current}\n{ADDRESS}"
        ask_api(token, "setChatDescription", {**dest, "description": new})
        if ask_api(token, "getChat", dest).get("description") != new:
            raise RuntimeError("Description could not be verified.")
        print("Verified the website in the channel description.")
        return

    pinned = info.get("pinned_message") or {}
    if pinned.get("text") == INTRO:
        print(f"Already pinned. {CHANNEL}/{pinned['message_id']}")
        return
    if not rights.get("can_post_messages"):
        raise RuntimeError("This bot cannot post in the Dro channel.")
    # A transport error can mean Telegram already accepted a message.
    # Do not retry a send blindly, even for a transient failure.
    payload = {**dest, "text": INTRO, "link_preview_options": {"is_disabled": True}}
    reply = send_once(token, "sendMessage", json.dumps(payload).encode(), "application/json")
    message_id = reply["result"]["message_id"]
    print(f"Published {CHANNEL}/{message_id}", flush=True)
    if not can_pin:
        raise RuntimeError("Introduction sent. The bot lacks permission to pin. Do not send it again.")
    ask_api(token, "pinChatMessage", {**dest, "message_id": message_id, "disable_notification": True})
    pinned = ask_api(token, "getChat", dest).get("pinned_message") or {}
    if pinned.get("message_id") != message_id:
        raise RuntimeError("Could not verify the pin. Check the existing message before any further action.")
    print(f"Verified the pinned introduction at {CHANNEL}/{message_id}")


if __name__ == "__main__":
    try:
        maintain(os.environ["TELEGRAM_BOT_TOKEN"], os.environ["TELEGRAM_CHAT_ID"], os.environ["CHANNEL_ACTION"])
    except (TelegramError, RuntimeError) as error:
        raise SystemExit(str(error)) from None
