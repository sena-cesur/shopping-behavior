"""Turn a Google Takeout export into shopping events.

Reads two kinds of files, recognised by content because file and folder names
depend on the account language:
  * Chrome history: {"Browser History": [{"url", "time_usec", ...}]}
    (a Safari export looks similar; parse_safari.py reads those)
  * My Activity (Chrome and Search): [{"titleUrl", "time", "products", ...}]
"""
import re
from urllib.parse import parse_qs, urlsplit

import pandas as pd

from raw_files import iter_members, load_json
from shopping_sites import normalize, site_from_host, site_from_query

TIMEZONE = "Europe/Istanbul"
SESSION_GAP = pd.Timedelta(minutes=30)      # a longer gap starts a new session
REPEAT_VISIT = pd.Timedelta(seconds=5)      # reloads, or one visit seen in both files
REPEAT_SEARCH = pd.Timedelta(minutes=2)     # result pages of the same search
GOOGLE_HOST = re.compile(r"^(www\.)?google\.[a-z.]+$")
COLUMNS = ["time", "kind", "key", "site", "from_browser"]


def parse_url(url):
    """Return (kind, key, site) for a URL, or None if it is not a web page."""
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not host:
        return None
    if GOOGLE_HOST.match(host):
        params = parse_qs(parts.query)
        if parts.path == "/url":            # redirect wrapper around the real page
            target = (params.get("q") or params.get("url") or [""])[0]
            return parse_url(target) if target.startswith("http") else None
        if parts.path == "/search" and params.get("q"):
            query = params["q"][0]
            return "search", normalize(query) or query, site_from_query(query)
    return "visit", f"{host}{parts.path}?{parts.query}", site_from_host(host)


def _records(data):
    """Yield (raw time, unit, url, from_browser) from either Takeout format."""
    if isinstance(data, dict) and (data.get("metadata") or {}).get("browser_name", "Chrome") == "Chrome":
        for rows in data.values():
            for row in rows if isinstance(rows, list) else []:
                if isinstance(row, dict) and "time_usec" in row and row.get("url"):
                    yield row["time_usec"], "us", row["url"], True
    elif isinstance(data, list):
        for row in data:
            if isinstance(row, dict) and row.get("titleUrl") and row.get("time") and "products" in row:
                products = " ".join(map(str, row["products"])).lower()
                yield row["time"], None, row["titleUrl"], "chrome" in products


def _drop_repeats(events, window):
    events = events.sort_values(["key", "time"])
    repeated = events["time"] - events.groupby("key")["time"].shift() <= window
    return events[~repeated]


def load_events(raw_dir):
    """All page visits and Google searches, in local time, without duplicates."""
    rows, html_found = [], False
    for name, read in iter_members(raw_dir):
        lower = name.lower()
        if re.search(r"(activity|etkinli\w*|history|tarih|geçmiş)\.html$", lower):
            html_found = True
        # Instagram files are handled by parse_instagram.py.
        if not lower.endswith(".json") or "instagram" in lower:
            continue
        for time, unit, url, from_browser in _records(load_json(name, read)):
            parsed = parse_url(url)
            if parsed:
                stamp = pd.Timestamp(int(time), unit=unit, tz="UTC") if unit else pd.Timestamp(time)
                rows.append((stamp, *parsed, from_browser))
    if not rows:
        hint = " The export has HTML files: request it again and choose JSON." if html_found else ""
        raise SystemExit("No Google Takeout history found in data/raw." + hint)
    if html_found:
        print("NOTE: HTML files in the Takeout export are not read. If My Activity is HTML, choose JSON.")

    events = pd.DataFrame(rows, columns=COLUMNS)
    events["time"] = pd.to_datetime(events["time"], utc=True).dt.tz_convert(TIMEZONE)
    # Browser rows first, so the copy we keep remembers it came from the browser.
    events = events.sort_values("from_browser", ascending=False, kind="stable")
    visits = _drop_repeats(events[events["kind"] == "visit"], REPEAT_VISIT)
    searches = _drop_repeats(events[events["kind"] == "search"], REPEAT_SEARCH)
    return pd.concat([visits, searches]).sort_values("time").reset_index(drop=True)


def daily_shopping(events):
    """One row per day with shopping searches, visits, sessions and estimated minutes.

    other_visits counts visits to all other pages, as a measure of computer use.

    Time on a page = gap until the next visit or search of any kind. A gap over
    SESSION_GAP means the user left, so that page counts as 0. The estimate is
    therefore a lower bound; a day with one single visit has 0 minutes.
    """
    events = events.sort_values("time").copy()
    gap = events["time"].shift(-1) - events["time"]
    events["minutes"] = gap.where(gap <= SESSION_GAP).dt.total_seconds().fillna(0) / 60
    events["date"] = events["time"].dt.tz_localize(None).dt.normalize()

    shopping = events[events["site"].notna()]
    visits = shopping[shopping["kind"] == "visit"].copy()
    searches = shopping[shopping["kind"] == "search"]
    visits["new_session"] = ~(visits["time"].diff() <= SESSION_GAP)

    by_day = visits.groupby("date")
    daily = pd.DataFrame({
        "shop_visits": by_day.size(),
        "shop_sessions": by_day["new_session"].sum(),
        "shop_minutes_est": by_day["minutes"].sum().round(1),
        "n_shop_sites": by_day["site"].nunique(),
        "shop_searches": searches.groupby("date").size(),
        "other_visits": events[(events["kind"] == "visit") & events["site"].isna()].groupby("date").size(),
    })
    return daily.rename_axis("date")


def coverage(events):
    """First and last day of browser history and of search history (None if absent)."""
    dates = events["time"].dt.tz_localize(None).dt.normalize()
    ranges = {}
    for label, mask in {
        "visits": (events["kind"] == "visit") & events["from_browser"],
        "searches": events["kind"] == "search",
    }.items():
        ranges[label] = (dates[mask].min(), dates[mask].max()) if mask.any() else None
    return ranges
