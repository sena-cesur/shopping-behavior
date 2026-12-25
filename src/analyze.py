"""Test H1-H4 on data/processed/daily.csv.

Usage: python src/analyze.py      (after src/build_daily.py)
For Chrome and Safari together:
    python src/analyze.py --daily data/processed/daily_combined.csv --out data/processed/results_combined.csv --no-figures

Model: Poisson regression on daily counts, so every effect reads as a percent
change. All models control for weekday, holidays, campaign days and a slow trend.
  H1  Instagram ~ exam period
  H2  shopping  ~ exam period + Instagram today + Instagram yesterday
  H3  shopping  ~ exam period                       (total effect)
  H4  H3 minus H2 exam effect = the part that goes together with Instagram

95% intervals come from a block bootstrap: whole 2-week blocks of days are
redrawn, because neighbouring days are alike and do not count as separate evidence.
They are still slightly too narrow: on simulated days with no real effect, "clear"
results showed up about 8% of the time instead of 5%, so treat borderline ones with care.
The results describe association, not causation.
"""
import argparse
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm

ROOT = Path(__file__).resolve().parents[1]
MAIN_OUTCOME = "shop_visits"
# The same tests on other shopping measures, to see if the answer depends on the choice.
OTHER_OUTCOMES = ["shop_day", "shop_sessions", "shop_minutes_est", "shop_searches"]
# The main test again on fewer days or with one more control. Name -> (days to keep, extra control).
NEAR_EXAM_DAYS = 21
CHECKS = {
    "without September": (lambda d: d.index.month != 9, None),
    "only days near exams": (
        lambda d: (d["days_to_next_exam"] <= NEAR_EXAM_DAYS) | (d["days_since_last_exam"] <= NEAR_EXAM_DAYS), None),
    "same computer use": (lambda d: d["other_visits"].notna(), "other_visits"),
}
BLOCK_DAYS = 14
MIN_ACTIVE_DAYS = 20       # days with any shopping needed to fit the model
MIN_EXAM_PERIODS = 8       # fewer separate exam periods than this triggers a warning
EXAM = ["exam_period", "post_exam"]
IG = ["ig_today", "ig_yesterday"]


def load_daily(path):
    if not Path(path).exists():
        raise SystemExit(f"{path} not found. Run src/build_daily.py first.")
    return pd.read_csv(path, parse_dates=["date"]).set_index("date")


def count_exam_periods(daily):
    """Exams closer than a week apart form one continuous period."""
    period = daily["exam_period"]
    return int(((period == 1) & (period.shift(fill_value=0) == 0)).sum())


def model_table(daily):
    """Predictors for every model. Instagram is in doublings (log2 of actions + 1)."""
    table = daily[EXAM].astype(float)
    table["ig_today"] = np.log2(daily["ig_total"] + 1)
    table["ig_yesterday"] = table["ig_today"].shift()
    for day in range(1, 7):
        table[f"weekday_{day}"] = (daily["weekday"] == day).astype(float)
    table["is_holiday"] = daily["is_holiday"].astype(float)
    table["is_campaign_day"] = daily["is_campaign_day"].astype(float)
    if "safari_covered" in daily:       # days seen by two browsers show more shopping
        table["safari_covered"] = daily["safari_covered"].astype(float)
    trend = np.linspace(-1, 1, len(daily))
    table["trend"], table["trend_squared"] = trend, trend ** 2
    return sm.add_constant(table)


def fit(y, x):
    """Poisson coefficients (log scale) as a Series."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return pd.Series(sm.GLM(y.to_numpy(), x.to_numpy(), family=sm.families.Poisson()).fit().params, x.columns)


def estimate(table, instagram, shopping):
    """All effects on the log scale, from one set of days."""
    without_ig = table.drop(columns=IG)
    on_instagram = fit(instagram, without_ig.drop(columns="safari_covered", errors="ignore"))
    total = fit(shopping, without_ig)
    direct = fit(shopping, table)
    return {
        "H1 exam period -> Instagram": on_instagram["exam_period"],
        "H1 after exam -> Instagram": on_instagram["post_exam"],
        "H2 Instagram -> shopping (same + next day)": direct["ig_today"] + direct["ig_yesterday"],
        "H2 same day only": direct["ig_today"],
        "H2 next day only": direct["ig_yesterday"],
        "H3 exam period -> shopping": total["exam_period"],
        "H3 after exam -> shopping": total["post_exam"],
        "H4 through Instagram": total["exam_period"] - direct["exam_period"],
        "H4 direct": direct["exam_period"],
    }


def _resample(n, rng):
    starts = rng.integers(0, n, size=int(np.ceil(n / BLOCK_DAYS)))
    return ((starts[:, None] + np.arange(BLOCK_DAYS)) % n).ravel()[:n]


def percent(log_effect):
    return (np.exp(log_effect) - 1) * 100


def analyze(daily, outcome=MAIN_OUTCOME, repeats=1000, seed=210, check=None):
    """Percent effects with 95% intervals for one shopping measure."""
    table = model_table(daily)
    keep = True
    if check:
        choose_days, control = CHECKS[check]
        keep = choose_days(daily)
        if control:
            table[control] = np.log2(daily[control] + 1)
    usable = keep & table.notna().all(axis=1) & daily[outcome].notna() & daily["ig_total"].notna()
    table, days = table[usable], daily[usable]
    instagram, shopping = days["ig_total"].astype(float), days[outcome].astype(float)
    if (shopping > 0).sum() < MIN_ACTIVE_DAYS:
        raise ValueError(f"only {(shopping > 0).sum()} days with {outcome} above 0 (need {MIN_ACTIVE_DAYS})")
    if any(days[column].nunique() < 2 for column in EXAM):
        raise ValueError("the days do not include both exam and ordinary days")

    point = pd.Series(estimate(table, instagram, shopping))
    rng, draws = np.random.default_rng(seed), []
    while len(draws) < repeats:
        rows = _resample(len(table), rng)
        sample = table.iloc[rows]
        if sample[EXAM].sum().min() == 0 or shopping.iloc[rows].sum() == 0:
            continue
        draws.append(estimate(sample, instagram.iloc[rows], shopping.iloc[rows]))
    low, high = np.percentile(pd.DataFrame(draws)[point.index], [2.5, 97.5], axis=0)

    result = pd.DataFrame({"effect_pct": percent(point), "low_pct": percent(low), "high_pct": percent(high)})
    result["verdict"] = np.select(
        [result["low_pct"] > 0, result["high_pct"] < 0], ["increase", "decrease"], "not clear")
    result.insert(0, "check", check or "main")
    result.insert(0, "outcome", outcome)
    return result.rename_axis("effect").reset_index()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--daily", default=ROOT / "data" / "processed" / "daily.csv", type=Path)
    parser.add_argument("--out", default=ROOT / "data" / "processed" / "results.csv", type=Path)
    parser.add_argument("--figures", default=ROOT / "figures", type=Path)
    parser.add_argument("--no-figures", action="store_true")
    parser.add_argument("--repeats", default=1000, type=int, help="bootstrap repeats")
    args = parser.parse_args()

    daily = load_daily(args.daily)
    periods = count_exam_periods(daily)
    print(f"{len(daily)} days, {periods} separate exam periods")
    if periods < MIN_EXAM_PERIODS:
        print(f"WARNING: with fewer than {MIN_EXAM_PERIODS} exam periods the exam results are weak evidence, "
              "and the intervals may be too narrow.")

    results = []
    for outcome in [MAIN_OUTCOME] + [o for o in OTHER_OUTCOMES if o in daily]:
        try:
            results.append(analyze(daily, outcome, args.repeats))
        except ValueError as problem:
            if outcome == MAIN_OUTCOME:
                raise SystemExit(f"Cannot run the analysis: {problem}")
            print(f"Skipped {outcome}: {problem}")
    results += [analyze(daily, repeats=args.repeats, check=check) for check in CHECKS]
    results = pd.concat(results, ignore_index=True)
    results.round(1).to_csv(args.out, index=False)
    print(results.round(1).to_string(index=False))
    print("\nH2 is the change that goes with twice as many Instagram actions. Other effects compare with ordinary days.")

    if args.no_figures:
        return
    import plots
    plots.draw_all(daily, results[results["outcome"] == MAIN_OUTCOME], args.figures)
    print(f"Wrote {args.out} and the figures in {args.figures}")


if __name__ == "__main__":
    main()
