"""Build data/processed/daily.csv: one row per day, counts only.

If data/raw also has Safari exports, daily_combined.csv counts shopping in both browsers.

Usage: put the Google Takeout and Instagram exports (zips are fine) in data/raw, then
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


def load_exams(path):
    exams = pd.read_csv(path, sep=None, engine="python", encoding="utf-8-sig", dtype=str).dropna(how="all")
    missing = {"date", "course", "type"} - set(exams.columns)
    if missing:
        raise SystemExit(f"exam_calendar.csv is missing column(s): {', '.join(sorted(missing))}")
    dates = pd.to_datetime(exams["date"].str.strip(), format="%Y-%m-%d", errors="coerce")
    if dates.isna().any():
        bad = ", ".join(exams.loc[dates.isna(), "date"].fillna("(empty)"))
        raise SystemExit(f"exam_calendar.csv: dates must look like 2026-01-10. Fix: {bad}")
    if exams["course"].isin(["COURSE101", "COURSE102"]).any():
        print("WARNING: exam_calendar.csv still has the example courses COURSE101/COURSE102.")
    return exams.assign(date=dates).sort_values("date")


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


def build(raw_dir, exam_path):
    exams = load_exams(exam_path)
    google = parse_google.load_events(raw_dir)
    instagram = parse_instagram.load_events(raw_dir)

    shop, ig = parse_google.daily_shopping(google), parse_instagram.daily_instagram(instagram)
    google_range, ig_range = parse_google.coverage(google), parse_instagram.coverage(instagram)
    active = ig_range[ig_range.index.isin(parse_instagram.ACTIVE)]
    if google_range["visits"] is None:
        raise SystemExit("Takeout has no Chrome history. Select Chrome, or My Activity > Chrome, and export again.")
    if active.empty:
        raise SystemExit("The Instagram export has no likes, comments, stories or saves.")

    print("\nDays covered by each source:")
    for label, span in google_range.items():
        if span:
            print(f"  google {label:<22}{span[0].date()} to {span[1].date()}")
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

    return daily.join(exam_columns(days, exams)).join(calendar_columns(days))


def build_combined(raw_dir, daily):
    """The same days with shopping pages from Chrome and Safari, or None without Safari.

    shop_visits is the sum of both browsers; shop_day is 1 if there was any. shop_day
    is the fairer measure, because Safari keeps only the last visit to each page.
    Days without Safari data are empty in shop_visits_safari, and safari_covered = 0,
    so the model can tell them apart from days without shopping.
    """
    safari = parse_safari.load_events(raw_dir)
    if safari.empty:
        return None
    chrome = parse_google.load_events(raw_dir)
    hosts = shop_hosts(pd.concat([chrome["key"], safari["key"]]))

    def shopping_per_day(events):
        visits = events[events["kind"] == "visit"]
        shopping = visits[visits["site"].notna() | visits["key"].str.split("/").str[0].isin(hosts)]
        dates = shopping["time"].dt.tz_localize(None).dt.normalize()
        return shopping.groupby(dates).size().reindex(daily.index, fill_value=0)

    shop_columns = [c for c in daily.columns if c.startswith("shop_") or c == "n_shop_sites"]
    combined = daily.drop(columns=shop_columns)
    covered = parse_safari.covered_days(safari, daily.index)
    from_chrome, from_safari = shopping_per_day(chrome), shopping_per_day(safari)
    combined.insert(0, "shop_visits", from_chrome + from_safari)
    combined.insert(1, "shop_day", (combined["shop_visits"] > 0).astype(int))
    combined.insert(2, "shop_visits_chrome", from_chrome)
    combined.insert(3, "shop_visits_safari", from_safari.where(covered == 1).astype("Int64"))
    combined.insert(4, "safari_covered", covered)
    return combined


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--raw", default=ROOT / "data" / "raw", type=Path)
    parser.add_argument("--exams", default=ROOT / "data" / "exam_calendar.csv", type=Path)
    parser.add_argument("--out", default=ROOT / "data" / "processed" / "daily.csv", type=Path)
    args = parser.parse_args()
    daily = build(args.raw, args.exams)
    daily.to_csv(args.out)
    print(f"\nWrote {args.out}: {len(daily)} days, {daily['exam_period'].sum()} in an exam period, "
          f"{(daily['shop_visits'] > 0).sum()} with a shopping visit.")
    combined = build_combined(args.raw, daily)
    if combined is not None:
        path = args.out.with_name(args.out.stem + "_combined.csv")
        combined.to_csv(path)
        print(f"Wrote {path}: Safari covers {combined['safari_covered'].sum()} of the {len(combined)} days.")


if __name__ == "__main__":
    main()
