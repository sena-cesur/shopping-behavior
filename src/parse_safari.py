"""Read Safari history exports: {"metadata": {"browser_name": "Safari"}, "history": [...]}.

Every row is one visit, so the same page can appear many times. The result has
the same columns as parse_google.load_events, so both browsers can be joined.
"""
import pandas as pd

from parse_google import COLUMNS, REPEAT_VISIT, TIMEZONE, _drop_repeats, parse_url
from raw_files import iter_members, load_json


def is_safari(data):
    return isinstance(data, dict) and (data.get("metadata") or {}).get("browser_name") == "Safari"


def load_events(raw_dir):
    """All Safari visits in local time. A visit found in several exports is kept once."""
    rows = []
    for name, read in iter_members(raw_dir):
        if not name.lower().endswith(".json") or "instagram" in name.lower():
            continue
        data = load_json(name, read)
        if is_safari(data):
            for page in data["history"]:
                parsed = parse_url(page["url"])
                if parsed:
                    rows.append((page["time_usec"], *parsed, True))
    events = pd.DataFrame(rows, columns=COLUMNS)
    events["time"] = pd.to_datetime(events["time"], unit="us", utc=True).dt.tz_convert(TIMEZONE)
    return _drop_repeats(events, REPEAT_VISIT).sort_values("time").reset_index(drop=True)
