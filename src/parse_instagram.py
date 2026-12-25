"""Turn an Instagram JSON export into daily activity counts.

Only timestamps are kept. Usernames, comment text and links are never stored.
Direct messages are not used: raw_files.py skips the messages folder.
"""
import hashlib
import json
import re

import pandas as pd

from raw_files import iter_members, load_json

TIMEZONE = "Europe/Istanbul"

# File name -> daily column. File names were checked against public descriptions
# of the export, not yet against a real one: see the "unused files" printout.
FILE_COLUMNS = [
    (r"liked_(posts|comments)", "ig_likes"),
    (r"(post|reels)_comments(_\d+)?", "ig_comments"),
    (r"(story_likes|polls|quizzes|questions|emoji_sliders|emoji_story_reactions|countdowns|story_reaction.*)",
     "ig_story_interactions"),
    (r"(posts(_\d+)?|stories|reels|igtv_videos)", "ig_shared"),
    (r"saved_posts", "ig_saves"),
    (r"ads_clicked", "ig_ads_clicked"),
    (r"(ads_viewed|posts_viewed|videos_watched)", "ig_views"),
]

# Actions the user takes. Ads and views usually reach back only a short time,
# so they stay out of the total and are reported separately.
ACTIVE = ["ig_likes", "ig_comments", "ig_story_interactions", "ig_shared", "ig_saves"]
COLUMNS = ACTIVE + ["ig_ads_clicked", "ig_views"]
TIME_KEYS = ("timestamp", "creation_timestamp", "taken_at")


def _column_for(path):
    stem = path.rsplit("/", 1)[-1].rsplit(".", 1)[0].lower()
    for pattern, column in FILE_COLUMNS:
        if re.fullmatch(pattern, stem):
            return column
    return None


def _records(data):
    """Exports are a list, or a dict holding lists under a named key."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        lists = [v for v in data.values() if isinstance(v, list)]
        return [row for rows in lists for row in rows] if lists else [data]
    return []


def _find_time(record):
    """Return the outermost timestamp in a record; its place differs by file."""
    level = [record]
    while level:
        deeper = []
        for node in level:
            if isinstance(node, dict):
                for key in TIME_KEYS:
                    if isinstance(node.get(key), (int, float)) and node[key] > 0:
                        return node[key]
                deeper.extend(node.values())
            elif isinstance(node, list):
                deeper.extend(node)
        level = deeper
    return None


def load_events(raw_dir):
    """Return a table with one row per Instagram action: time and column."""
    rows, unused, html_found = [], set(), False

    def add(column, time, record):
        digest = hashlib.sha1(json.dumps(record, sort_keys=True).encode()).hexdigest()
        rows.append((column, time / 1000 if time > 1e11 else time, digest))

    for name, read in iter_members(raw_dir):
        lower = name.lower()
        if lower.endswith(".html") and "instagram" in lower:
            html_found = True
        if not lower.endswith(".json"):
            continue
        column = _column_for(name)
        if column is None:
            if "instagram" in lower:
                unused.add(name.rsplit("/", 1)[-1])
            continue
        for record in _records(load_json(name, read)):
            time = _find_time(record)
            if time:
                add(column, time, record)

    if not rows:
        hint = " The export is HTML: request it again and choose JSON." if html_found else ""
        raise SystemExit("No Instagram activity found in data/raw." + hint)
    if unused:
        print(f"Instagram files not used ({len(unused)}): " + ", ".join(sorted(unused)))

    # The digest removes copies when the same export is present twice.
    events = pd.DataFrame(rows, columns=["column", "time", "digest"]).drop_duplicates()
    events["time"] = pd.to_datetime(events["time"], unit="s", utc=True).dt.tz_convert(TIMEZONE)
    return events[["time", "column"]].sort_values("time").reset_index(drop=True)


def daily_instagram(events):
    """One row per day, one column per kind of activity, plus ig_total."""
    dates = events["time"].dt.tz_localize(None).dt.normalize().rename("date")
    daily = pd.crosstab(dates, events["column"]).reindex(columns=COLUMNS, fill_value=0)
    daily.columns.name = None
    daily["ig_total"] = daily[ACTIVE].sum(axis=1)
    return daily


def coverage(events):
    """First and last day of each kind of activity."""
    dates = events["time"].dt.tz_localize(None).dt.normalize()
    return dates.groupby(events["column"]).agg(["min", "max", "size"])
