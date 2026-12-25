"""Check the analysis on simulated days where the true effects are known.

Everything is written to a temporary folder, never to figures/ or data/.
"""
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import analyze  # noqa: E402
import build_daily  # noqa: E402
import plots  # noqa: E402


def simulate(exam_to_ig=0.0, ig_to_shop=0.0, exam_to_shop=0.0, seed=1, days=730):
    """Made-up daily table. Arguments are effects on the log scale."""
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2024-09-01", periods=days, name="date")
    exams = pd.DataFrame({"date": dates[np.sort(rng.choice(np.arange(20, days - 20), 16, replace=False))]})
    daily = build_daily.exam_columns(dates, exams).join(build_daily.calendar_columns(dates))

    def mood():     # slowly changing daily noise, so neighbouring days are alike
        values = np.zeros(days)
        for i in range(1, days):
            values[i] = 0.6 * values[i - 1] + rng.normal(0, 0.4)
        return values

    period = daily["exam_period"].to_numpy()
    daily["ig_total"] = rng.poisson(np.exp(2.5 + exam_to_ig * period + mood()))
    ig = np.log2(daily["ig_total"].to_numpy() + 1)
    daily["shop_visits"] = rng.poisson(np.exp(1.0 + ig_to_shop * (ig - 3.5) + exam_to_shop * period + mood()))
    daily["other_visits"] = rng.poisson(50, days)
    daily["chrome_covered"] = (np.arange(days) >= 60).astype(int)
    return daily


class AnalysisTest(unittest.TestCase):
    def effects(self, **kwargs):
        return analyze.analyze(simulate(**kwargs), repeats=100).set_index("effect")

    def test_finds_an_effect_that_goes_through_instagram(self):
        result = self.effects(exam_to_ig=0.7, ig_to_shop=0.4, days=1460)
        self.assertEqual(result.loc["H1 exam period -> Instagram", "verdict"], "increase")
        self.assertEqual(result.loc["H2 same day only", "verdict"], "increase")
        self.assertEqual(result.loc["H4 through Instagram", "verdict"], "increase")
        self.assertLess(result.loc["H2 same day only", "low_pct"], analyze.percent(0.4))
        self.assertGreater(result.loc["H2 same day only", "high_pct"], analyze.percent(0.4))

    def test_direct_effect_is_not_credited_to_instagram(self):
        result = self.effects(exam_to_shop=0.8, days=1460)
        self.assertEqual(result.loc["H3 exam period -> shopping", "verdict"], "increase")
        self.assertEqual(result.loc["H4 direct", "verdict"], "increase")
        self.assertLess(abs(result.loc["H4 through Instagram", "effect_pct"]), 10)

    def test_checks_keep_the_right_days(self):
        daily = simulate(exam_to_shop=0.8)
        for check in analyze.CHECKS:
            self.assertEqual(set(analyze.analyze(daily, repeats=5, check=check)["check"]), {check})
        near = daily[analyze.CHECKS["only days near exams"][0](daily)]
        self.assertTrue(((near["days_to_next_exam"] <= 21) | (near["days_since_last_exam"] <= 21)).all())
        self.assertLess(len(near), len(daily))

    def test_too_little_shopping_is_refused(self):
        daily = simulate()
        daily["shop_visits"] = 0
        with self.assertRaisesRegex(ValueError, "only 0 days"):
            analyze.analyze(daily, repeats=10)

    def test_figures_are_written(self):
        daily = simulate(exam_to_ig=0.5)
        with tempfile.TemporaryDirectory() as folder:
            plots.draw_all(daily, analyze.analyze(daily, repeats=20), Path(folder))
            self.assertEqual(len(list(Path(folder).glob("*.png"))), 3)


if __name__ == "__main__":
    unittest.main()
