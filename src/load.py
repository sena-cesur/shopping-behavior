"""Read the raw exports in data/raw. Every reader returns times in Istanbul time.

Only times and, for browsing, the shop a page belongs to are kept. Page titles,
usernames and links never leave this file.
"""
import json
from pathlib import Path
from urllib.parse import urlsplit

import pandas as pd

TIMEZONE = "Europe/Istanbul"

# Instagram files with something the user did, and the name used for it.
INSTAGRAM_FILES = {
    "liked_posts.json": "likes",
    "liked_comments.json": "likes",
    "saved_posts.json": "saves",
    "story_likes.json": "stories",
    "polls.json": "stories",
    "quizzes.json": "stories",
    "questions.json": "stories",
    "emoji_sliders.json": "stories",
}


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def read_shop_sites(path):
    if not Path(path).exists():
        raise SystemExit(f"{path} not found. It lists the shopping sites, one per line.")
    lines = (line.split("#")[0].strip().lower() for line in Path(path).read_text(encoding="utf-8").splitlines())
    return {line for line in lines if line}


def shop_of(url, sites):
    """The listed site a URL belongs to, or None. Subdomains count: m.trendyol.com is trendyol.com."""
    parts = (urlsplit(url).hostname or "").lower().split(".")
    for start in range(len(parts) - 1):
        name = ".".join(parts[start:])
        if name in sites:
            return name
    return None


def read_browsing(raw_dir, sites):
    """One row per page from Chrome and Safari: time, browser, shop (None if not a shop).

    Chrome keeps every visit. Safari keeps each address once, at its last visit, so
    Safari shows on which days something was visited but undercounts how often.
    """
    rows = []
    for path in sorted(Path(raw_dir).rglob("*.json")):
        if "instagram" in str(path.relative_to(raw_dir)).lower():
            continue
        data = read_json(path)
        if not isinstance(data, dict):
            continue
        if "Browser History" in data:
            browser, pages = "chrome", data["Browser History"]
        elif (data.get("metadata") or {}).get("browser_name") == "Safari":
            browser, pages = "safari", data["history"]
        else:
            continue
        for page in pages:
            if page["url"].startswith(("http://", "https://")):
                rows.append((page["time_usec"], browser, shop_of(page["url"], sites)))
    if not rows:
        raise SystemExit(f"No Chrome or Safari history found in {raw_dir}.")
    pages = pd.DataFrame(rows, columns=["time", "browser", "shop"])
    pages["time"] = pd.to_datetime(pages["time"], unit="us", utc=True).dt.tz_convert(TIMEZONE)
    return pages.sort_values("time").reset_index(drop=True)


def _first_timestamp(record):
    """The timestamp nearest the top of a record; its place differs between files."""
    level = [record]
    while level:
        deeper = []
        for item in level:
            if isinstance(item, dict):
                for key in ("timestamp", "timestamp_value"):
                    if item.get(key):
                        return item[key]
                deeper.extend(item.values())
            elif isinstance(item, list):
                deeper.extend(item)
        level = deeper
    return None


def read_instagram(raw_dir):
    """One row per action on Instagram: time, kind."""
    rows = []
    for path in sorted(Path(raw_dir).rglob("*.json")):
        kind = INSTAGRAM_FILES.get(path.name)
        if kind is None:
            continue
        data = read_json(path)
        records = data if isinstance(data, list) else [r for v in data.values() if isinstance(v, list) for r in v]
        rows += [(time, kind) for time in map(_first_timestamp, records) if time]
    if not rows:
        raise SystemExit(f"No Instagram activity found in {raw_dir}.")
    actions = pd.DataFrame(rows, columns=["time", "kind"])
    actions["time"] = pd.to_datetime(actions["time"], unit="s", utc=True).dt.tz_convert(TIMEZONE)
    return actions.sort_values("time").reset_index(drop=True)


def read_exams(path):
    """date, course, type, grade. The file uses Turkish headers: tarih, ders_adi, sinav_turu, not."""
    exams = pd.read_csv(path, encoding="utf-8-sig")
    exams = exams.rename(columns={"tarih": "date", "ders_adi": "course", "sinav_turu": "type", "not": "grade"})
    exams["date"] = pd.to_datetime(exams["date"], format="%Y-%m-%d")
    return exams[["date", "course", "type", "grade"]].sort_values("date").reset_index(drop=True)
