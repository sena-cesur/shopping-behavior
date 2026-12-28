"""Test H1-H4 on data/processed/daily.csv; write results.csv and the figures.

Usage: python src/analyze.py      (after src/build_daily.py)

The main shopping measure is shop_sessions: separate times per day that a shopping
site was opened in Chrome. One long evening on one site counts once, so a single
binge does not decide the result. The other measures are robustness checks.

Each effect comes from a Poisson regression on daily counts and is a percent change:
  H1  Instagram actions ~ exam period
  H2  shopping ~ exam period + Instagram today + Instagram yesterday
  H3  shopping ~ exam period
  H4  the part of H3 that disappears when Instagram is added (as in H2)
All of them hold weekday, holidays, sale days and a slow trend constant.

Two measures of uncertainty:
  * 95% interval: redraw 2-week blocks of days, since neighbouring days are alike.
  * shift test (H1, H3): slide the exam calendar along the year and see how often a
    wrong calendar gives an effect at least as large. Useful with few exam periods.
"""
import argparse
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm

ROOT = Path(__file__).resolve().parents[1]
BLOCK_DAYS = 14
NEAR_EXAM_DAYS = 21
EXAM, IG = ["exam_period", "after_exam"], ["ig_today", "ig_yesterday"]


def near_exam(daily):
    return (daily["days_to_exam"] <= NEAR_EXAM_DAYS) | (daily["days_since_exam"] <= NEAR_EXAM_DAYS)


def outside_busiest_month(daily):
    month = daily.index.to_period("M")
    return month != daily["shop_pages"].groupby(month).sum().idxmax()


# name -> shopping measure, days to keep, extra control
RUNS = {
    "main": ("shop_sessions", None, None),
    "shopping pages": ("shop_pages", None, None),
    "any shopping that day": ("shop_day", None, None),
    "only days near exams": ("shop_sessions", near_exam, None),
    "without busiest month": ("shop_sessions", outside_busiest_month, None),
    "same computer use": ("shop_sessions", None, "computer_use"),
    "with Safari, from autumn 2025": ("shop_day_any_browser", None, "has_chrome"),
}


def load_daily(path):
    if not Path(path).exists():
        raise SystemExit(f"{path} not found. Run src/build_daily.py first.")
    return pd.read_csv(path, parse_dates=["date"]).set_index("date")


def predictors(daily):
    table = daily[EXAM].astype(float)
    table["ig_today"] = np.log2(daily["ig_actions"] + 1)        # one step = twice as many actions
    table["ig_yesterday"] = table["ig_today"].shift()
    for day in range(1, 7):
        table[f"weekday_{day}"] = (daily["weekday"] == day).astype(float)
    table[["holiday", "sale"]] = daily[["holiday", "sale"]].astype(float)
    trend = np.linspace(-1, 1, len(daily))
    table["trend"], table["trend_squared"] = trend, trend ** 2
    return sm.add_constant(table)


def poisson(y, x):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return pd.Series(sm.GLM(np.asarray(y), x.to_numpy(), family=sm.families.Poisson()).fit().params, x.columns)


def effects(table, instagram, shopping):
    """All effects on the log scale."""
    without_ig = table.drop(columns=IG)
    # Browser controls describe how shopping was recorded, not Instagram.
    ig = poisson(instagram, without_ig.drop(columns=["computer_use", "has_chrome"], errors="ignore"))
    total, direct = poisson(shopping, without_ig), poisson(shopping, table)
    return {
        "H1 exam period -> Instagram": ig["exam_period"],
        "H2 Instagram -> shopping": direct["ig_today"] + direct["ig_yesterday"],
        "H3 exam period -> shopping": total["exam_period"],
        "H3 after exam -> shopping": total["after_exam"],
        "H4 through Instagram": total["exam_period"] - direct["exam_period"],
    }


def percent(log_effect):
    return (np.exp(np.clip(log_effect, -20, 20)) - 1) * 100


def shift_test(table, y, column="exam_period"):
    """Share of shifted exam calendars with an effect at least as large as the real one."""
    x = table.drop(columns=IG)
    real, n = abs(poisson(y, x)[column]), len(x)
    shifted = []
    for days in range(BLOCK_DAYS, n - BLOCK_DAYS + 1):
        moved = x.copy()
        moved[EXAM] = np.roll(x[EXAM].to_numpy(), days, axis=0)
        shifted.append(abs(poisson(y, moved)[column]))
    return (1 + np.sum(np.array(shifted) >= real)) / (1 + len(shifted))


def run(daily, name="main", repeats=2000, seed=210):
    """All effects for one entry of RUNS."""
    outcome, choose_days, control = RUNS[name]
    daily = daily.assign(shop_day=(daily["shop_sessions"] > 0).where(daily["shop_sessions"].notna()).astype(float))
    table = predictors(daily)
    if control == "computer_use":
        table[control] = np.log2(daily["chrome_pages"] - daily["shop_pages"] + 1)
    elif control:
        table[control] = daily[control].astype(float)
    keep = daily[outcome].notna() & table.notna().all(axis=1)
    if choose_days:
        keep &= choose_days(daily)
    table, instagram, shopping = table[keep], daily.loc[keep, "ig_actions"], daily.loc[keep, outcome].astype(float)

    real = pd.Series(effects(table, instagram, shopping))
    rng, draws, n = np.random.default_rng(seed), [], len(table)
    while len(draws) < repeats:
        starts = rng.integers(0, n, size=n // BLOCK_DAYS + 1)
        rows = ((starts[:, None] + np.arange(BLOCK_DAYS)) % n).ravel()[:n]
        exam_days = table["exam_period"].iloc[rows]
        if 0 < exam_days.sum() < n and shopping.iloc[rows].sum() > 0:
            draws.append(effects(table.iloc[rows], instagram.iloc[rows], shopping.iloc[rows]))
    low, high = np.nanpercentile(pd.DataFrame(draws)[real.index], [2.5, 97.5], axis=0)

    result = pd.DataFrame({"effect_pct": percent(real), "low_pct": percent(low), "high_pct": percent(high)})
    result["clear"] = (result["low_pct"] > 0) | (result["high_pct"] < 0)
    if name == "main":
        result["shift_test_p"] = pd.Series({
            "H1 exam period -> Instagram": shift_test(table, instagram),
            "H3 exam period -> shopping": shift_test(table, shopping),
        })
    result.insert(0, "days", n)
    result.insert(0, "run", name)
    return result.rename_axis("effect").reset_index()


def exam_periods(daily):
    period = daily["exam_period"]
    return int(((period == 1) & (period.shift(fill_value=0) == 0)).sum())


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repeats", type=int, default=2000)
    args = parser.parse_args()
    processed = ROOT / "data" / "processed"
    daily = load_daily(processed / "daily.csv")
    chrome = daily[daily["has_chrome"] == 1]
    print(f"{len(chrome)} days with Chrome, {exam_periods(chrome)} separate exam periods")

    results = pd.concat([run(daily, name, args.repeats) for name in RUNS], ignore_index=True)
    results.to_csv(processed / "results.csv", index=False, float_format="%.3f")
    print(results.round(2).to_string(index=False))

    exams_path = processed / "exams.csv"
    if exams_path.exists():
        exams = pd.read_csv(exams_path)
        print(f"\nExploratory, not a hypothesis: rank correlation with the grade over {len(exams)} exams")
        for column in ("ig_per_day", "shop_sessions_per_day"):
            print(f"  {column}: {exams['grade'].corr(exams[column], method='spearman'):+.2f}")

    import figures
    figures.draw_all(daily, results, ROOT / "figures")


if __name__ == "__main__":
    main()
