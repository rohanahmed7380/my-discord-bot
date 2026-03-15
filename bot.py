import os
import re
import xml.etree.ElementTree as ET
import time
from datetime import datetime, timedelta, timezone
from typing import List, Dict
from collections import OrderedDict

from dotenv import load_dotenv
import requests

# Load variables from .env file (if present)
load_dotenv()

# ─── YouTube channels to track ───────────────────────────────────────────────
CHANNELS = [
    ("MrBeast",               "UCX6OQ3DkcsbYNE6H8uQQuVA"),
    ("Thugs of Pakistan",     "@ThugsofPakistan"),
    ("Nomi",                  "@nomiofficial"),
    ("Sharum Ki Sketchbook",  "UCtFqF_n4D_Xy0B7T10p0l9g"),
    ("WildLens by Abrar",     "@wildlensbyabrar"),
    ("Mustafa Hanif",         "@MustafaHanif"),
    ("Zubair Riaz",           "UCND9hBoyzS9-tERUK2BKE3w"),
    ("Abdul Malik Fareed",    "@AbdulMalikFareed"),
]

# How often to check for new videos (in seconds) — default 1 hour
CHECK_INTERVAL = int(os.getenv("CHECK_INTERVAL", "3600"))

YOUTUBE_RSS_BY_ID  = "https://www.youtube.com/feeds/videos.xml?channel_id={}"
YOUTUBE_HANDLE_URL = "https://www.youtube.com/{}"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0 Safari/537.36"
    )
}

ATOM_NS = {"atom": "http://www.w3.org/2005/Atom"}

# Color palette for channel embeds
CHANNEL_COLORS = [
    0xFF0033, 0x5865F2, 0x22C55E, 0xF59E0B,
    0x8B5CF6, 0xEC4899, 0x06B6D4, 0xF97316,
]


# ─── Webhook URL ──────────────────────────────────────────────────────────────
def get_env_webhook_url() -> str:
    url = os.getenv("DISCORD_WEBHOOK_URL", "").strip().strip('"').strip("'")
    if not url:
        raise RuntimeError("DISCORD_WEBHOOK_URL environment variable is not set.")
    if not url.startswith("https://discord.com/api/webhooks/"):
        raise RuntimeError(f"Invalid Discord webhook URL. Got: {url[:60]}...")
    return url


# ─── Channel ID resolution ───────────────────────────────────────────────────
_channel_id_cache: Dict[str, str] = {}


def resolve_channel_id(handle: str) -> str:
    url = YOUTUBE_HANDLE_URL.format(handle)
    resp = requests.get(url, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    for pattern in [
        r'<meta\s+itemprop="identifier"\s+content="(UC[^"]+)"',
        r'"externalId"\s*:\s*"(UC[^"]+)"',
        r'"channelId"\s*:\s*"(UC[^"]+)"',
        r'youtube\.com/channel/(UC[\w-]+)',
    ]:
        match = re.search(pattern, resp.text)
        if match:
            return match.group(1)
    raise RuntimeError(f"Could not resolve channel ID for handle: {handle}")


def get_channel_id(identifier: str) -> str:
    if identifier.startswith("UC"):
        return identifier
    if identifier in _channel_id_cache:
        return _channel_id_cache[identifier]
    cid = resolve_channel_id(identifier)
    _channel_id_cache[identifier] = cid
    return cid


# ─── Video fetching ──────────────────────────────────────────────────────────
def fetch_recent_videos(display_name: str, identifier: str, days: int = 7) -> List[Dict[str, str]]:
    try:
        channel_id = get_channel_id(identifier)
    except Exception as e:
        print(f"  [WARN] Could not resolve {display_name}: {e}")
        return []

    feed_url = YOUTUBE_RSS_BY_ID.format(channel_id)
    try:
        resp = requests.get(feed_url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
    except Exception as e:
        print(f"  [WARN] Could not fetch RSS for {display_name}: {e}")
        return []

    root = ET.fromstring(resp.text)
    entries = root.findall("atom:entry", ATOM_NS)
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    videos: List[Dict[str, str]] = []

    for entry in entries:
        published_el = entry.find("atom:published", ATOM_NS)
        title_el = entry.find("atom:title", ATOM_NS)
        link_el = entry.find("atom:link", ATOM_NS)
        if published_el is None or title_el is None or link_el is None:
            continue
        try:
            pub_date = datetime.fromisoformat(published_el.text.strip().replace("Z", "+00:00"))
        except ValueError:
            continue
        if pub_date < cutoff:
            continue
        videos.append({
            "channel": display_name,
            "title": title_el.text.strip() if title_el.text else "Untitled",
            "url": link_el.get("href", ""),
            "published": pub_date.strftime("%b %d, %Y %H:%M UTC"),
        })

    return videos


def scrape_all_channels() -> List[Dict[str, str]]:
    all_videos: List[Dict[str, str]] = []
    for display_name, identifier in CHANNELS:
        print(f"  Fetching: {display_name}...")
        vids = fetch_recent_videos(display_name, identifier)
        all_videos.extend(vids)
        print(f"    Found {len(vids)} recent video(s)")
    return all_videos


# ─── Discord sending ─────────────────────────────────────────────────────────
def get_video_id(url: str) -> str:
    match = re.search(r'[?&]v=([\w-]+)', url)
    if match:
        return match.group(1)
    match = re.search(r'/watch/([\w-]+)', url)
    if match:
        return match.group(1)
    return ""


def get_thumbnail_url(video_url: str) -> str:
    vid = get_video_id(video_url)
    return f"https://img.youtube.com/vi/{vid}/hqdefault.jpg" if vid else ""


def build_discord_embeds(videos: List[Dict[str, str]]) -> List[dict]:
    if not videos:
        return []

    channel_names = list(OrderedDict.fromkeys(v["channel"] for v in videos))
    channel_color_map = {
        name: CHANNEL_COLORS[i % len(CHANNEL_COLORS)]
        for i, name in enumerate(channel_names)
    }

    embeds = []
    for v in videos:
        thumbnail = get_thumbnail_url(v["url"])
        embed = {
            "author": {"name": f"📺 {v['channel']}"},
            "title": v["title"],
            "url": v["url"],
            "color": channel_color_map.get(v["channel"], 0x5865F2),
            "footer": {"text": f"📅 {v['published']}"},
        }
        if thumbnail:
            embed["image"] = {"url": thumbnail}
        embeds.append(embed)

    return embeds


def send_to_discord(videos: List[Dict[str, str]]) -> int:
    webhook_url = get_env_webhook_url()

    if not videos:
        payload = {
            "content": "📭 No new videos found from tracked channels in the last 7 days.",
            "allowed_mentions": {"parse": []},
        }
        resp = requests.post(webhook_url, json=payload, timeout=15)
        if resp.status_code == 404:
            raise RuntimeError("Discord returned 404 — webhook URL is invalid or deleted.")
        resp.raise_for_status()
        return 0

    embeds = build_discord_embeds(videos)
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    sent = 0

    for i in range(0, len(embeds), 10):
        batch = embeds[i: i + 10]
        payload = {
            "content": f"🎬 **Latest YouTube uploads (past 7 days)**\n_Checked: {timestamp}_" if i == 0 else None,
            "embeds": batch,
            "allowed_mentions": {"parse": []},
        }
        resp = requests.post(webhook_url, json=payload, timeout=15)
        if resp.status_code == 404:
            raise RuntimeError("Discord returned 404 — webhook URL is invalid or deleted.")
        resp.raise_for_status()
        sent += len(batch)
        if i + 10 < len(embeds):
            time.sleep(1)

    return sent


# ─── Main loop ────────────────────────────────────────────────────────────────
_previously_sent_urls: set = set()


def run_check():
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    print(f"\n[{now_str}] Starting check cycle...")

    try:
        videos = scrape_all_channels()
        new_videos = [v for v in videos if v["url"] not in _previously_sent_urls]

        if new_videos:
            print(f"  Sending {len(new_videos)} new video(s) to Discord...")
            send_to_discord(new_videos)
            for v in new_videos:
                _previously_sent_urls.add(v["url"])
            print(f"  ✅ Sent successfully!")
        else:
            print("  No new videos to send.")

        print(f"  Total: {len(videos)} videos found, {len(new_videos)} new")

    except Exception as e:
        print(f"  ❌ Error: {e}")


if __name__ == "__main__":
    print("=" * 50)
    print("  YouTube Tracker Bot — Always Online")
    print(f"  Checking every {CHECK_INTERVAL // 60} minutes")
    print(f"  Tracking {len(CHANNELS)} channels")
    print("=" * 50)

    while True:
        run_check()
        next_time = datetime.now(timezone.utc) + timedelta(seconds=CHECK_INTERVAL)
        print(f"  Next check at: {next_time.strftime('%H:%M:%S UTC')}\n")
        time.sleep(CHECK_INTERVAL)
