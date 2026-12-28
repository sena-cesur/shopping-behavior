"""Run with: python -m unittest discover tests      (made-up data only)"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import build_daily  # noqa: E402
import load  # noqa: E402

SITES = {"trendyol.com", "hm.com"}


def seconds(text):
    return int(pd.Timestamp(text, tz="Europe/Istanbul").timestamp())


def page(text, url="https://example.com/"):
    return {"url": url, "title": "x", "time_usec": seconds(text) * 1_000_000}


class RawToDailyTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.raw = Path(folder.name)
        shop = "https://www.trendyol.com/elbise"
        self.write("Takeout/Chrome/Tarih.json", {"Browser History": [
            page("2026-03-01 12:00"),
            page("2026-03-05 10:00", shop), page("2026-03-05 10:20", shop), page("2026-03-05 10:45", shop),
            page("2026-03-05 15:00", shop),
            page("2026-03-06 00:30", "https://www2.hm.com/tr"),
            page("2026-03-20 12:00"),
        ]})
        self.write("Safari/History.json", {"metadata": {"browser_name": "Safari"}, "history": [
            page("2026-02-20 12:00"), page("2026-02-23 12:00", shop), page("2026-03-15 12:00")]})
        self.write("instagram-x/likes/liked_posts.json", [
            {"timestamp": seconds("2026-03-02 10:00"), "label_values": [{"timestamp_value": 5}]}] * 2)
        self.write("instagram-x/likes/liked_comments.json", {"likes_comment_likes": [
            {"title": "u", "string_list_data": [{"timestamp": seconds("2026-03-05 10:00")}]}]})
        self.write("instagram-x/messages/message_1.json", {"messages": [{"timestamp": seconds("2026-03-05 10:00")}]})
        (self.raw / "sinavlar.csv").write_text(
            "tarih,ders_adi,sinav_turu,not\n2026-03-10,A,Final,90\n2026-03-12,B,Final,70\n", encoding="utf-8")

        self.pages = load.read_browsing(self.raw, SITES)
        self.exams = load.read_exams(self.raw / "sinavlar.csv")
        self.daily = build_daily.build_daily(self.pages, load.read_instagram(self.raw), self.exams)

    def write(self, name, data):
        path = self.raw / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")

    def test_shop_names(self):
        self.assertEqual(load.shop_of("https://m.trendyol.com/x", SITES), "trendyol.com")
        self.assertIsNone(load.shop_of("https://nottrendyol.com/", SITES))
        self.assertIsNone(load.shop_of("https://google.com/search?q=trendyol.com", SITES))

    def test_sessions(self):
        day = self.daily.loc["2026-03-05"]
        self.assertEqual((day["shop_pages"], day["shop_sessions"]), (4, 2))      # gaps of 20 and 25 minutes do not split
        self.assertEqual(self.daily.loc["2026-03-06", "shop_sessions"], 1)       # 00:30 belongs to the new day

    def test_no_data_is_empty_and_no_shopping_is_zero(self):
        self.assertTrue(pd.isna(self.daily.loc["2026-02-25", "shop_sessions"]))  # before Chrome history
        self.assertEqual(self.daily.loc["2026-03-04", "shop_sessions"], 0)
        self.assertTrue(pd.isna(self.daily.loc["2026-02-27", "shop_day_any_browser"]))
        self.assertEqual(self.daily.loc["2026-02-26":"2026-03-14", "has_safari"].sum(), 0)

    def test_range_of_days(self):
        self.assertEqual(self.daily.index[0], pd.Timestamp("2026-02-24"))        # 14 days before the first exam
        self.assertEqual(self.daily.index[-1], pd.Timestamp("2026-03-19"))       # last full day of history

    def test_instagram_counts_and_ignores_messages(self):
        self.assertEqual(self.daily.loc["2026-03-02", "ig_actions"], 2)
        self.assertEqual(self.daily.loc["2026-03-05", "ig_actions"], 1)

    def test_exam_periods(self):
        self.assertEqual(self.daily.index[self.daily["exam_period"] == 1].day.tolist(), list(range(3, 13)))
        self.assertEqual(self.daily.index[self.daily["after_exam"] == 1].day.tolist(), [13, 14, 15])

    def test_grades_stay_out_of_the_daily_table(self):
        self.assertFalse({"grade", "course"} & set(self.daily.columns))
        self.assertEqual(build_daily.exam_weeks(self.daily, self.exams)["grade"].tolist(), [90, 70])

    def test_sale_days(self):
        table = build_daily.calendar_columns(pd.date_range("2026-11-01", "2026-12-31"))
        sales = table.index[table["sale"] == 1].strftime("%m-%d").tolist()
        self.assertEqual(sales, ["11-10", "11-11", "11-12", *[f"11-{d}" for d in range(23, 31)], "12-12"])


if __name__ == "__main__":
    unittest.main()
