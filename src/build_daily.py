"""Turn the raw exports into data/processed/daily.csv (one row per day, counts only)
and data/processed/exams.csv (one row per exam, with the week before it; not in git).

Usage: python src/build_daily.py
"""
from pathlib import Path

import holidays
import numpy as np
import pandas as pd

import load

ROOT = Path(__file__).resolve().parents[1]
BEFORE_EXAM = 7                             # exam period: the 7 days before an exam and the exam day
AFTER_EXAM = 3                              # after exam: the next 3 days, unless another exam is near
SESSION_GAP = pd.Timedelta(minutes=30)      # a longer break between shop pages starts a new session
SAFARI_GAP = 4                              # Safari has no data where it is silent for more days than this
CALENDAR_MARGIN = pd.Timedelta(days=14)     # how far beyond the first and last listed exam to trust the list


def day_of(times):
    return times.dt.tz_localize(None).dt.normalize()


def shopping_per_day(pages, days):
    """Sessions and pages on shopping sites per day."""
    shop = pages[pages["shop"].notna()]
    new_session = ~(shop["time"].diff() <= SESSION_GAP)
    by_day = pd.DataFrame({"session": new_session, "page": 1}).groupby(day_of(shop["time"])).sum()
    return by_day.reindex(days, fill_value=0).astype(int)


def safari_days(pages, days):
    """1 on days inside a stretch of Safari history, 0 in its long gaps."""
    active = pd.DatetimeIndex(day_of(pages["time"]).unique()).sort_values()
    covered = pd.Series(0, index=days)
    for i, day in enumerate(active):
        if i and (day - active[i - 1]).days - 1 <= SAFARI_GAP:
            covered.loc[active[i - 1]:day] = 1
        elif day in covered.index:
            covered.loc[day] = 1
    return covered


def exam_columns(days, exam_dates):
    dates = np.array(sorted(set(exam_dates)), dtype="datetime64[D]")
    distance = (dates[None, :] - days.values.astype("datetime64[D]")[:, None]).astype(int)
    until = np.where(distance >= 0, distance, 9999).min(axis=1)
    since = np.where(distance < 0, -distance, 9999).min(axis=1)
    table = pd.DataFrame({"days_to_exam": until, "days_since_exam": since}, index=days)
    table["exam_period"] = (table["days_to_exam"] <= BEFORE_EXAM).astype(int)
    table["after_exam"] = ((table["days_since_exam"] <= AFTER_EXAM) & (table["exam_period"] == 0)).astype(int)
    return table.replace(9999, np.nan)


def calendar_columns(days):
    turkish = holidays.country_holidays("TR", years=sorted(set(days.year)))
    # Big sales: 11.11, the week of Black Friday up to Cyber Monday, and 12.12.
    sales = pd.DatetimeIndex([])
    for year in sorted(set(days.year)):
        november = pd.Timestamp(year, 11, 1)
        fourth_thursday = november + pd.Timedelta(days=(3 - november.day_of_week) % 7 + 21)
        black_friday = fourth_thursday + pd.Timedelta(days=1)
        sales = sales.append([pd.date_range(f"{year}-11-10", f"{year}-11-12"), pd.DatetimeIndex([f"{year}-12-12"]),
                              pd.date_range(black_friday - pd.Timedelta(days=4), black_friday + pd.Timedelta(days=3))])
    return pd.DataFrame({
        "weekday": days.day_of_week,        # Monday = 0
        "holiday": [int(day.date() in turkish) for day in days],
        "sale": days.isin(sales).astype(int),
    }, index=days)


def build_daily(pages, actions, exams):
    chrome, safari = pages[pages["browser"] == "chrome"], pages[pages["browser"] == "safari"]
    seen = day_of(pages["time"])
    # The first and last day of history are partial, so they are left out.
    start = max(seen.min() + pd.Timedelta(days=1), exams["date"].min() - CALENDAR_MARGIN)
    end = min(seen.max() - pd.Timedelta(days=1), exams["date"].max() + CALENDAR_MARGIN)
    days = pd.date_range(start, end, name="date")

    in_chrome, in_both = shopping_per_day(chrome, days), shopping_per_day(pages, days)
    chrome_seen = day_of(chrome["time"])
    has_chrome = pd.Series((days > chrome_seen.min()) & (days < chrome_seen.max()), index=days)
    has_safari = safari_days(safari, days) == 1
    kinds = pd.crosstab(day_of(actions["time"]), actions["kind"]).reindex(days, fill_value=0)

    daily = pd.DataFrame(index=days)
    # Empty, not 0, where a browser has no data.
    daily["shop_sessions"] = in_chrome["session"].where(has_chrome).astype("Int64")
    daily["shop_pages"] = in_chrome["page"].where(has_chrome).astype("Int64")
    daily["chrome_pages"] = chrome.groupby(chrome_seen).size().reindex(days, fill_value=0).where(has_chrome).astype("Int64")
    daily["shop_day_any_browser"] = (in_both["page"] > 0).astype(int).where(has_chrome | has_safari).astype("Int64")
    daily["has_chrome"], daily["has_safari"] = has_chrome.astype(int), has_safari.astype(int)
    daily = daily.join(kinds.add_prefix("ig_"))
    daily["ig_actions"] = kinds.sum(axis=1)
    return daily.join(exam_columns(days, exams["date"])).join(calendar_columns(days))


def exam_weeks(daily, exams):
    """Average day in the week up to each exam, for exams whose whole week was seen by Chrome."""
    rows = []
    for exam in exams.itertuples(index=False):
        week = daily.loc[exam.date - pd.Timedelta(days=BEFORE_EXAM):exam.date]
        if len(week) == BEFORE_EXAM + 1 and week["has_chrome"].all():
            rows.append({**exam._asdict(), "ig_per_day": week["ig_actions"].mean(),
                         "shop_sessions_per_day": week["shop_sessions"].astype(float).mean()})
    return pd.DataFrame(rows)


def main():
    raw, out = ROOT / "data" / "raw", ROOT / "data" / "processed"
    pages = load.read_browsing(raw, load.read_shop_sites(ROOT / "data" / "shop_sites.txt"))
    actions, exams = load.read_instagram(raw), load.read_exams(raw / "sinavlar.csv")
    daily = build_daily(pages, actions, exams)
    daily.to_csv(out / "daily.csv")
    exam_weeks(daily, exams).to_csv(out / "exams.csv", index=False, float_format="%.3f")

    for name, group in pages.groupby("browser"):
        print(f"{name}: {len(group)} pages, {group['time'].min().date()} to {group['time'].max().date()}")
    print(f"daily.csv: {len(daily)} days, {daily.index[0].date()} to {daily.index[-1].date()}")
    print(f"  seen by Chrome: {daily['has_chrome'].sum()}, by Safari: {daily['has_safari'].sum()}, "
          f"by neither: {daily['shop_day_any_browser'].isna().sum()}")
    print(f"  in an exam period: {daily['exam_period'].sum()}, days with shopping in Chrome: {(daily['shop_sessions'] > 0).sum()}")


if __name__ == "__main__":
    main()
