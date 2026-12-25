"""Run with: python -m unittest discover tests   (uses made-up data only)"""
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import build_daily  # noqa: E402
from raw_files import load_json  # noqa: E402
from shopping_sites import site_from_host, site_from_query  # noqa: E402


def utc(text):
    return pd.Timestamp(text, tz="UTC")


def seconds(text):
    return int(utc(text).timestamp())


def chrome(text, url):
    return {"url": url, "title": "x", "time_usec": seconds(text) * 1_000_000}


def activity(text, url, product):
    return {"header": product, "title": "x", "titleUrl": url, "time": text + "Z", "products": [product]}


class PipelineTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.raw = Path(folder.name) / "raw"
        self.raw.mkdir()
        self.exams = Path(folder.name) / "exams.csv"
        self.exams.write_text("date,course,type\n2026-03-10,A,midterm\n2026-03-12,B,midterm\n")

        shop = "https://www.trendyol.com/elbise"
        google = {
            "Takeout/Chrome/Geçmiş.json": {"Browser History": [
                chrome("2026-03-01T09:00:00", "https://example.com/"),
                chrome("2026-03-05T10:00:00", shop),
                chrome("2026-03-05T10:04:00", "https://www.zara.com/tr/"),
                chrome("2026-03-05T10:10:00", "https://example.com/"),
                chrome("2026-03-05T15:00:00", shop),                        # last page: 0 minutes
                chrome("2026-03-06T22:30:00", shop),                        # 01:30 on 7 March in Istanbul
                chrome("2026-03-20T09:00:00", "https://example.com/"),
            ]},
            "Takeout/Etkinliğim/Chrome/Etkinliğim.json": [
                activity("2026-03-05T10:00:01.500", "https://www.google.com/url?q=" + shop, "Chrome"),  # duplicate
            ],
            "Takeout/Etkinliğim/Arama/Etkinliğim.json": [
                activity("2026-03-04T12:00:00.000", "https://www.google.com/search?q=TRENDYOL+elbise", "Arama"),
                activity("2026-03-04T12:01:00", "https://www.google.com/search?q=trendyol+elbise", "Arama"),
                activity("2026-03-04T13:00:00", "https://www.google.com/search?q=mango+tarifi", "Arama"),
                activity("2026-03-20T13:00:00", "https://www.google.com/search?q=hava", "Arama"),
            ],
        }
        base = "your_instagram_activity/"

        instagram = {
            base + "likes/liked_posts.json": {"likes_media_likes": [
                {"title": "u", "string_list_data": [{"href": "a", "timestamp": seconds("2026-03-02T10:00:00")}]},
                {"title": "u", "string_list_data": [{"href": "b", "timestamp": seconds("2026-03-02T10:00:00")}]},
            ]},
            base + "likes/liked_comments.json": [
                {"timestamp": seconds("2026-03-05T10:00:00"), "label_values": [{"timestamp_value": 5}]}],
            base + "comments/post_comments_1.json": [
                {"string_map_data": {"Yorum": {"value": "x"}, "Zaman": {"timestamp": seconds("2026-03-05T11:00:00")}}}],
            base + "media/stories.json": {"ig_stories": [{"creation_timestamp": seconds("2026-03-25T11:00:00")}]},
            "messages/inbox/ali_1/message_1.json": {"participants": [], "messages": [
                {"sender_name": "x", "timestamp_ms": seconds("2026-03-05T12:00:00") * 1000}]},
            "ads_information/ads_and_topics/ads_clicked.json": {"x": [
                {"string_list_data": [{"timestamp": seconds("2026-03-18T10:00:00")}]}]},
        }
        self.write_zip("takeout.zip", google)
        self.write_zip("instagram.zip", instagram)

    def write_zip(self, name, files):
        with zipfile.ZipFile(self.raw / name, "w") as archive:
            for path, data in files.items():
                archive.writestr(path, json.dumps(data))

    def build(self):
        return build_daily.build(self.raw, self.exams)

    def test_shopping(self):
        day = self.build().loc["2026-03-05"]
        self.assertEqual(day["shop_visits"], 3)
        self.assertEqual(day["shop_sessions"], 2)
        self.assertEqual(day["n_shop_sites"], 2)
        self.assertAlmostEqual(day["shop_minutes_est"], 10)
        self.assertEqual(day["other_visits"], 1)
        daily = self.build()
        self.assertEqual(daily.loc["2026-03-06", "shop_visits"], 0)
        self.assertEqual(daily.loc["2026-03-07", "shop_visits"], 1)
        self.assertEqual(daily.loc["2026-03-04", "shop_searches"], 1)
        self.assertTrue(pd.isna(daily.loc["2026-03-03", "shop_searches"]))

    def test_instagram(self):
        daily = self.build()
        self.assertEqual(daily.loc["2026-03-02", "ig_likes"], 2)
        day = daily.loc["2026-03-05"]
        self.assertEqual((day["ig_likes"], day["ig_comments"], day["ig_total"]), (1, 1, 2))
        self.assertTrue(pd.isna(day["ig_ads_clicked"]))
        self.assertEqual(daily.loc["2026-03-18", "ig_ads_clicked"], 1)

    def test_message_files_are_never_opened(self):
        opened = []

        def spy(name, read):
            opened.append(name)
            return load_json(name, read)

        with mock.patch("parse_instagram.load_json", spy), mock.patch("parse_google.load_json", spy):
            daily = self.build()
        self.assertTrue(opened)
        self.assertFalse([name for name in opened if "message" in name])
        self.assertFalse([column for column in daily.columns if "message" in column])

    def test_same_export_twice_is_not_double_counted(self):
        before = self.build()
        for name in ("takeout", "instagram"):
            (self.raw / f"{name}-copy.zip").write_bytes((self.raw / f"{name}.zip").read_bytes())
        pd.testing.assert_frame_equal(before, self.build())

    def test_unzipped_folders_give_the_same_table(self):
        before = self.build()
        for name in ("takeout", "instagram"):
            with zipfile.ZipFile(self.raw / f"{name}.zip") as archive:
                archive.extractall(self.raw / f"{name}-folder")
            (self.raw / f"{name}.zip").unlink()
        pd.testing.assert_frame_equal(before, self.build())

    def add_safari(self, name, pages):
        history = [{"url": url, "time_usec": seconds(time) * 1_000_000, "visit_count": 1} for time, url in pages]
        self.write_zip(name, {"Safari/History.json": {"metadata": {"browser_name": "Safari"}, "history": history}})

    def test_safari_visits_are_added(self):
        before = self.build()
        shop = "https://www.zara.com/tr/phone"
        self.add_safari("phone.zip", [("2026-03-05T18:00:00", shop), ("2026-03-08T09:00:00", shop)])
        self.add_safari("mac.zip", [
            ("2026-03-05T18:00:00", shop),                          # same visit in both exports
            ("2026-03-06T09:00:00", "https://smallshop.com/products/1"),
        ])
        after = self.build()
        self.assertEqual(after.loc["2026-03-05", "shop_visits"], before.loc["2026-03-05", "shop_visits"] + 1)
        self.assertEqual(after.loc["2026-03-08", "shop_visits"], 1)     # a repeated page is a new visit
        self.assertEqual(after.loc["2026-03-06", "shop_visits"], 1)

    def test_safari_extends_the_days_before_chrome(self):
        self.add_safari("mac.zip", [("2026-02-26T09:00:00", "https://example.com/a")])
        self.exams.write_text("tarih,ders_adi,sinav_turu,not\n2026-03-10,A,Final,90\n")
        liked = {"x": [{"timestamp": seconds("2026-02-25T10:00:00")}]}
        self.write_zip("more_instagram.zip", {"likes/liked_posts.json": liked})
        daily = self.build()
        self.assertEqual(str(daily.index[0].date()), "2026-02-26")
        self.assertEqual(daily.index[daily["chrome_covered"] == 0].strftime("%m-%d").tolist(), ["02-26", "02-27", "02-28"])

    def test_grades_are_never_kept(self):
        self.exams.write_text("tarih,ders_adi,sinav_turu,not\n2026-03-10,A,Final,90\n")
        self.assertEqual(list(build_daily.load_exams(self.exams).columns), ["date", "course", "type"])

    def test_days_and_exam_columns(self):
        daily = self.build()
        self.assertEqual(str(daily.index[0].date()), "2026-03-02")      # first day in every source
        self.assertEqual(str(daily.index[-1].date()), "2026-03-20")
        self.assertEqual(daily.index[daily["is_exam_day"] == 1].day.tolist(), [10, 12])
        self.assertEqual(daily.index[daily["exam_period"] == 1].day.tolist(), list(range(3, 13)))
        self.assertEqual(daily.index[daily["post_exam"] == 1].day.tolist(), [13, 14, 15])

    def test_calendar(self):
        days = pd.date_range("2025-11-01", "2025-12-31")
        table = build_daily.calendar_columns(days)
        campaign = [d.strftime("%m-%d") for d in table.index[table["is_campaign_day"] == 1]]
        self.assertEqual(campaign, ["11-10", "11-11", "11-12", "11-24", "11-25", "11-26", "11-27",
                                    "11-28", "11-29", "11-30", "12-01", "12-12"])
        days = pd.date_range("2026-10-28", "2026-10-30")
        self.assertEqual(build_daily.calendar_columns(days)["is_holiday"].tolist()[1:], [1, 0])

    def test_bad_exam_date_is_reported(self):
        self.exams.write_text("date,course,type\n10.03.2026,A,midterm\n")
        with self.assertRaisesRegex(SystemExit, "10.03.2026"):
            self.build()

    def test_sites(self):
        self.assertEqual(site_from_host("m.trendyol.com"), "trendyol")
        self.assertIsNone(site_from_host("nottrendyol.com"))
        self.assertIsNone(site_from_host("aws.amazon.com"))
        self.assertEqual(site_from_query("Çiçek Sepeti indirim"), "ciceksepeti")
        self.assertEqual(site_from_query("h&m kazak"), "hm")
        self.assertIsNone(site_from_query("mango tarifi"))


if __name__ == "__main__":
    unittest.main()
