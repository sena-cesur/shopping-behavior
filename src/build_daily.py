"""Build data/processed/daily.csv: one row per day, counts only.

Shopping is counted in Chrome and Safari together.

Usage: put the Google Takeout, Safari and Instagram exports (zips are fine) and the
exam list sinavlar.csv in data/raw, then
    python src/build_daily.py
"""
import argparse
from pathlib import Path

import holidays
import numpy as np
import pandas as pd

import parse_google
import parse_instagram
import parse_safari
from shopping_sites import shop_hosts

ROOT = Path(__file__).resolve().parents[1]
DAYS_BEFORE_EXAM = 7    # exam period = 7 days before an exam, and the exam day
DAYS_AFTER_EXAM = 3     # post-exam period = the 3 days after, if no exam is near
MAX_QUIET_DAYS = 4      # more days than this without any page is reported as a gap
# The exam list may have Turkish headers. Any other column, such as grades, is dropped.
EXAM_HEADERS = {"tarih": "date", "ders_adi": "course", "sinav_turu": "type"}


def load_exams(path):
    exams = pd.read_csv(path, sep=None, engine="python", encoding="utf-8-sig", dtype=str).dropna(how="all")
    exams = exams.rename(columns=EXAM_HEADERS)
    missing = {"date", "course", "type"} - set(exams.columns)
    if missing:
        raise SystemExit(f"The exam list is missing column(s): {', '.join(sorted(missing))}")
    dates = pd.to_datetime(exams["date"].str.strip(), format="%Y-%m-%d", errors="coerce")
    if dates.isna().any():
        bad = ", ".join(exams.loc[dates.isna(), "date"].fillna("(empty)"))
        raise SystemExit(f"Exam list: dates must look like 2026-01-10. Fix: {bad}")
    return exams.assign(date=dates)[["date", "course", "type"]].sort_values("date")


def exam_columns(days, exams):
    dates = np.sort(exams["date"].unique()).astype("datetime64[D]")
    today = days.values.astype("datetime64[D]")
    following = np.searchsorted(dates, today, side="left")     # first exam today or later
    until, since = np.full(len(days), np.nan), np.full(len(days), np.nan)
    has_next, has_last = following < len(dates), following > 0
    until[has_next] = (dates[following[has_next]] - today[has_next]).astype(int)
    since[has_last] = (today[has_last] - dates[following[has_last] - 1]).astype(int)
    table = pd.DataFrame({"days_to_next_exam": until, "days_since_last_exam": since}, index=days)
    table["is_exam_day"] = (until == 0).astype(int)
    table["exam_period"] = (until <= DAYS_BEFORE_EXAM).astype(int)
    table["post_exam"] = ((since <= DAYS_AFTER_EXAM) & (table["exam_period"] == 0)).astype(int)
    return table


def calendar_columns(days):
    table = pd.DataFrame({"weekday": days.day_of_week, "month": days.month}, index=days)   # Monday = 0
    table["is_weekend"] = (table["weekday"] >= 5).astype(int)
    turkish = holidays.country_holidays("TR", years=sorted(set(days.year)))
    table["is_holiday"] = [int(d.date() in turkish) for d in days]
    table["is_campaign_day"] = [int(_is_campaign(d)) for d in days]
    return table


def _is_campaign(day):
    """11.11 (10-12 Nov), Black Friday week up to Cyber Monday, and 12.12."""
    first = pd.Timestamp(day.year, 11, 1)
    black_friday = first + pd.Timedelta(days=(3 - first.day_of_week) % 7 + 21 + 1)
    return (
        (day.month == 11 and 10 <= day.day <= 12)
        or -4 <= (day - black_friday).days <= 3
        or (day.month == 12 and day.day == 12)
    )


def load_browsing(raw_dir):
    """Visits and searches from both browsers, and the first day Chrome covers."""
    chrome, safari = parse_google.load_events(raw_dir), parse_safari.load_events(raw_dir)
    events = pd.concat([chrome, safari] if len(safari) else [chrome]).sort_values("time").reset_index(drop=True)
    # Small shops are not in the site list; recognise them by their product or cart pages.
    host = events["key"].str.split("/").str[0]
    small_shop = (events["kind"] == "visit") & events["site"].isna() & host.isin(shop_hosts(events["key"]))
    events["site"] = events["site"].where(~small_shop, host)
    span = parse_google.coverage(chrome)["visits"]
    return events, span[0] if span else None


def report_gaps(events):
    active = pd.Series(events["time"].dt.tz_localize(None).dt.normalize().unique()).sort_values()
    quiet = active.diff().dt.days - 1
    for day, length in zip(active[quiet > MAX_QUIET_DAYS], quiet[quiet > MAX_QUIET_DAYS]):
        print(f"WARNING: no browsing at all in the {int(length)} days before {day.date()}. Missing data?")


def build(raw_dir, exam_path):
    exams = load_exams(exam_path)
    google, chrome_start = load_browsing(raw_dir)
    report_gaps(google)
    instagram = parse_instagram.load_events(raw_dir)

    shop, ig = parse_google.daily_shopping(google), parse_instagram.daily_instagram(instagram)
    google_range, ig_range = parse_google.coverage(google), parse_instagram.coverage(instagram)
    active = ig_range[ig_range.index.isin(parse_instagram.ACTIVE)]
    if google_range["visits"] is None:
        raise SystemExit("No browser history found. Export Chrome from Takeout, or the Safari history, again.")
    if active.empty:
        raise SystemExit("The Instagram export has no likes, comments, stories or saves.")

    print("\nDays covered by each source:")
    for label, span in google_range.items():
        if span:
            print(f"  browser {label:<21}{span[0].date()} to {span[1].date()}")
    for label, row in ig_range.iterrows():
        print(f"  {label:<29}{row['min'].date()} to {row['max'].date()}  ({row['size']} actions)")
    print(f"  exams{'':<24}{exams['date'].min().date()} to {exams['date'].max().date()}  ({len(exams)} exams)")

    # Outside the days a source covers, a zero would mean "no data", not "no
    # activity", so only days that every source covers are kept.
    margin = pd.Timedelta(days=14)
    start = max(google_range["visits"][0], active["min"].min(), exams["date"].min() - margin)
    end = min(google_range["visits"][1], active["max"].max(), exams["date"].max() + margin)
    if start > end:
        raise SystemExit("The sources do not overlap in time, see the dates above.")
    late = active.index[active["min"] > start + pd.Timedelta(days=30)]
    if len(late):
        print(f"WARNING: {', '.join(late)} starts more than 30 days after {start.date()}. "
              "If that is missing data and not a new habit, ig_total is too low before then.")

    days = pd.date_range(start, end, name="date")
    daily = pd.concat([ig.reindex(days, fill_value=0), shop.reindex(days).fillna(0)], axis=1)
    counts = [c for c in daily.columns if c != "shop_minutes_est"]
    daily[counts] = daily[counts].astype("Int64")

    # These can start later than the rest: leave them empty where not covered.
    spans = {"shop_searches": google_range["searches"]}
    for column in ("ig_ads_clicked", "ig_views"):
        spans[column] = tuple(ig_range.loc[column, ["min", "max"]]) if column in ig_range.index else None
    for column, span in spans.items():
        covered = (days >= span[0]) & (days <= span[1]) if span else np.zeros(len(days), bool)
        daily[column] = daily[column].where(covered)

    daily["chrome_covered"] = ((days >= chrome_start) if chrome_start is not None else np.zeros(len(days), bool)).astype(int)
    return daily.join(exam_columns(days, exams)).join(calendar_columns(days))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--raw", default=ROOT / "data" / "raw", type=Path)
    parser.add_argument("--exams", default=ROOT / "data" / "raw" / "sinavlar.csv", type=Path)
    parser.add_argument("--out", default=ROOT / "data" / "processed" / "daily.csv", type=Path)
    args = parser.parse_args()
    daily = build(args.raw, args.exams)
    daily.to_csv(args.out)
    print(f"\nWrote {args.out}: {len(daily)} days, {daily['exam_period'].sum()} in an exam period, "
          f"{(daily['shop_visits'] > 0).sum()} with a shopping visit.")


if __name__ == "__main__":
    main()
