"""Refresh the homepage's YouTube Shorts from the public series playlist."""

import json
import re
import textwrap
import xml.etree.ElementTree as ET
from datetime import datetime
from http.client import HTTPException
from pathlib import Path
from urllib.request import urlopen

PLAYLIST = "PLVpiBDI1Ti5A"
CHANNEL = "UCIpGx7F3BEvudNLrWLBU3lw"
FEED = f"https://www.youtube.com/feeds/videos.xml?playlist_id={PLAYLIST}"
OUTPUT = Path(__file__).resolve().parents[1] / "assets" / "shorts.json"
NS = {
    "": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
    "media": "http://search.yahoo.com/mrss/",
}

CURATED = {
    "evj6VUOMRfw": {
        "description": "An NVIDIA GPU reads the prompt. A Cerebras wafer generates "
                       "the answer, one token at a time. How does the handoff work?",
        "tags": ["Multi-silicon", "GPU", "SRAM"],
        "article": "https://gimletlabs.ai/blog/gpus-to-wafers",
    },
}


def fetch(url):
    with urlopen(url, timeout=15) as response:
        return response.read()


def details(description):
    prose = re.sub(r"(?<!\S)(?:https?://\S+|#\w+)", "", description)
    first_line = next((line for line in prose.splitlines() if line.strip()), "")
    article = re.search(r"(?<!\S)https://gimletlabs\.ai/blog/[\w-]+/?(?=\s|$)", description)
    tags = [
        tag for tag in re.findall(r"(?<!\S)#(\w+)", description)
        if tag.lower() not in {"shorts", "arithmeticallyintense"}
    ]
    return {
        "description": textwrap.shorten(first_line, width=160, placeholder="…"),
        "tags": list(dict.fromkeys(tags))[:3],
        "article": article[0] if article else "",
    }


def public_duration(item, video_id, get):
    content = item.find("media:group/media:content", NS)
    raw = content.get("duration", "") if content is not None else ""
    seconds = int(raw) if raw.isdecimal() else 0
    if not seconds:
        try:
            html = get(f"https://www.youtube.com/shorts/{video_id}")
        except (OSError, HTTPException):
            return ""
        match = re.search(
            rb"""<meta\s+itemprop=["']duration["']\s+content=["']PT(?:(\d+)M)?(?:(\d+)S)?["']""",
            html,
        )
        if not match:
            return ""
        seconds = int(match[1] or 0) * 60 + int(match[2] or 0)
    minutes, remainder = divmod(seconds, 60)
    return f"{minutes}:{remainder:02d}" if seconds else ""


def published(item):
    value = item.findtext("published", "", NS)
    timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if timestamp.tzinfo is None:
        raise ValueError("Missing time zone in YouTube publication date")
    return timestamp


def sync(output=OUTPUT, get=fetch):
    """Replace the last successful snapshot only after building a nonempty playlist."""
    feed = ET.fromstring(get(FEED))
    if (
        feed.findtext("yt:playlistId", "", NS) != PLAYLIST
        or feed.findtext("yt:channelId", "", NS) != CHANNEL
    ):
        raise ValueError("Unexpected YouTube playlist or owner")

    previous = json.loads(output.read_text(encoding="utf-8")) if output.exists() else []
    durations = {card["id"]: card.get("duration") or "" for card in previous}
    cards = {}
    for item in sorted(feed.findall("entry", NS), key=published, reverse=True):
        video_id = item.findtext("yt:videoId", "", NS)
        title = item.findtext("title", "", NS).strip()
        if (
            item.findtext("yt:channelId", "", NS) != CHANNEL
            or not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id)
            or not title
        ):
            raise ValueError("Invalid video in the Shorts playlist")
        if video_id in cards:
            continue
        description = item.findtext("media:group/media:description", "", NS)
        cards[video_id] = {
            "id": video_id,
            "title": title,
            **(CURATED.get(video_id) or details(description)),
            "duration": public_duration(item, video_id, get) or durations.get(video_id, ""),
        }
        if len(cards) == 4:
            break

    if not cards:
        raise ValueError("Empty Shorts playlist")
    snapshot = json.dumps(list(cards.values()), ensure_ascii=False, indent=2) + "\n"
    temp = output.with_suffix(".json.tmp")
    temp.write_text(snapshot, encoding="utf-8")
    temp.replace(output)


if __name__ == "__main__":
    sync()
