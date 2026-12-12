"""Use broad RSS categories to suggest a theme. Never import a news story."""

from __future__ import annotations

import datetime as dt
import email.utils
import http.client
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter

FEEDS = ("https://www.theguardian.com/world/rss", "https://www.theguardian.com/international/rss")
MAX_BYTES = 1_000_000
TAGS = {
    "sport": "sport", "football": "sport", "tennis": "sport", "basketball": "sport",
    "music": "music", "festivals": "music", "pop and rock": "music",
    "film": "film", "television": "film", "animation": "film",
    "science": "discovery", "space": "discovery", "astronomy": "discovery",
    "technology": "gadgets", "artificial intelligence (ai)": "gadgets", "games": "gadgets",
    "travel": "travel", "rail travel": "travel", "adventure travel": "travel",
    "books": "books", "fiction": "books", "poetry": "books",
    "food": "food", "baking": "food", "restaurants": "food",
    "wildlife": "nature", "animals": "nature", "birds": "nature", "gardens": "nature",
    "culture": "art", "art": "art", "photography": "art", "design": "art",
}


def categories(raw: bytes, now: dt.datetime) -> list[set[str]]:
    """Keep only fixed topic codes from the first 30 fresh entries per feed."""
    if len(raw) > MAX_BYTES or b"<!DOCTYPE" in raw.upper() or b"\x00" in raw:
        raise ValueError("Unexpected feed format")
    found = []
    for item in ET.fromstring(raw).findall("./channel/item")[:30]:
        try:
            stamp = email.utils.parsedate_to_datetime(item.findtext("pubDate") or "")
            age = now - stamp
        except (ValueError, TypeError, OverflowError):
            continue
        if dt.timedelta(0) <= age <= dt.timedelta(hours=48):
            tags = {(c.text or "").strip().casefold() for c in item.findall("category")}
            found.append({TAGS[t] for t in tags if t in TAGS})
    return found


def trending(now: dt.datetime, *, opener=urllib.request.urlopen) -> list[str]:
    """An unavailable feed simply contributes no topics to this week's shortlist."""
    scores = Counter()
    for url in FEEDS:
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "Dro/1.0 (+https://github.com/DemonazGH/Dro)"})
            with opener(request, timeout=8) as response:
                data = response.read(MAX_BYTES + 1)
            for tags in categories(data, now):
                scores.update(tags)
        except (OSError, http.client.HTTPException, ValueError, LookupError, ET.ParseError):
            print("A topic feed is unavailable. Continuing with the local questions.")
    return sorted(scores, key=lambda key: (-scores[key], key))
