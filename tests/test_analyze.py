"""Check the analysis on simulated years where the true effects are known."""
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import analyze  # noqa: E402
import build_daily  # noqa: E402
import figures  # noqa: E402


def simulate(exam_to_ig=0.0, ig_to_shop=0.0, exam_to_shop=0.0, days=1400, seed=1):
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2023-01-01", periods=days, name="date")
    exams = dates[np.sort(rng.choice(np.arange(20, days - 20), days // 45, replace=False))]
    daily = build_daily.exam_columns(dates, exams).join(build_daily.calendar_columns(dates))
    period = daily["exam_period"].to_numpy()
    daily["ig_actions"] = rng.poisson(np.exp(2.5 + exam_to_ig * period + rng.normal(0, 0.4, days)))
    ig = np.log2(daily["ig_actions"] + 1)
    daily["shop_sessions"] = rng.poisson(np.exp(0.3 + ig_to_shop * (ig - 3.5) + exam_to_shop * period))
    daily["shop_pages"] = daily["shop_sessions"] * 5
    daily["chrome_pages"] = daily["shop_pages"] + rng.poisson(50, days)
    daily["shop_day_any_browser"] = (daily["shop_sessions"] > 0).astype(int)
    daily["has_chrome"] = (np.arange(days) >= 60).astype(int)
    return daily


def main_effects(**kwargs):
    return analyze.run(simulate(**kwargs), repeats=100).set_index("effect")


class AnalyzeTest(unittest.TestCase):
    def test_effect_through_instagram_is_found(self):
        result = main_effects(exam_to_ig=0.7, ig_to_shop=0.4)
        for effect in ("H1 exam period -> Instagram", "H2 Instagram -> shopping", "H4 through Instagram"):
            self.assertTrue(result.loc[effect, "clear"] and result.loc[effect, "effect_pct"] > 0, effect)
        self.assertLess(result.loc["H1 exam period -> Instagram", "shift_test_p"], 0.05)

    def test_direct_effect_is_not_given_to_instagram(self):
        result = main_effects(exam_to_shop=-0.8)
        self.assertLess(result.loc["H3 exam period -> shopping", "high_pct"], 0)
        self.assertLess(abs(result.loc["H4 through Instagram", "effect_pct"]), 5)

    def test_every_run_works_and_figures_are_drawn(self):
        daily = simulate(days=500)
        results = pd.concat([analyze.run(daily, name, repeats=5) for name in analyze.RUNS])
        self.assertEqual(set(results["run"]), set(analyze.RUNS))
        with tempfile.TemporaryDirectory() as folder:
            figures.draw_all(daily, results, Path(folder))
            self.assertEqual(len(list(Path(folder).glob("*.png"))), 3)


if __name__ == "__main__":
    unittest.main()
