"""Read Safari history exports: {"metadata": {"browser_name": "Safari"}, "history": [...]}.

Two limits of these files matter for the analysis:
  * Each page appears once, at its last visit, so counts are pages, not visits.
  * History can have long gaps. A day inside a gap has no data, which is not the
    same as no browsing, so covered_days() marks the days that can be used.
"""
import pandas as pd

from parse_google import TIMEZONE, parse_url
from raw_files import iter_members, load_json

MAX_QUIET_DAYS = 4      # more days than this without any page counts as a gap


def is_safari(data):
    return isinstance(data, dict) and (data.get("metadata") or {}).get("browser_name") == "Safari"


def load_events(raw_dir):
    """All Safari pages in local time. A page found in several exports is kept once."""
    rows = []
    for name, read in iter_members(raw_dir):
        if not name.lower().endswith(".json") or "instagram" in name.lower():
            continue
        data = load_json(name, read)
        if is_safari(data):
            for page in data["history"]:
                parsed = parse_url(page["url"])
                if parsed:
                    rows.append((page["url"], page["time_usec"], *parsed))
    events = pd.DataFrame(rows, columns=["url", "time", "kind", "key", "site"])
    events["time"] = pd.to_datetime(events["time"], unit="us", utc=True).dt.tz_convert(TIMEZONE)
    events = events.sort_values("time").drop_duplicates("url", keep="last")
    return events.drop(columns="url").reset_index(drop=True)


def covered_days(events, days):
    """1 for each day inside a stretch of history without a long gap, else 0."""
    active = pd.DatetimeIndex(events["time"].dt.tz_localize(None).dt.normalize().unique()).sort_values()
    covered = pd.Series(0, index=days)
    start = previous = None
    for day in active:
        if start is not None and (day - previous).days > MAX_QUIET_DAYS:
            covered[start:previous] = 1
            start = day
        start, previous = start if start is not None else day, day
    if start is not None:
        covered[start:previous] = 1
    return covered
