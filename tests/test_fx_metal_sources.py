import json
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from vibecoding_project.adapters.fx_metal_sources import FrankfurterSource, MetalchartsHistorySource, MetalchartsSource
from vibecoding_project.domain.market import ReadStatus
from vibecoding_project.domain.market_collect import SourceError, Target

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
FX = json.loads((FIXTURES / "fx/usd_krw_normal.json").read_text(encoding="utf-8"))
METALS = json.loads((FIXTURES / "prices/metals_normal.json").read_text(encoding="utf-8"))
KEY = "METAL-SECRET-789"


def fake(response, calls=None):
    def http_get(url, headers):
        if calls is not None:
            calls.append((url, headers))
        if isinstance(response, Exception):
            raise response
        return response

    return http_get


class Frankfurter(unittest.TestCase):
    def test_rate_and_its_reference_date_are_read(self):
        reading = FrankfurterSource(fake((200, FX))).fetch(Target("USD/KRW", "KRW"))[0]
        self.assertEqual((reading.value, reading.as_of, reading.unit, reading.status),
                         (Decimal("1400.0"), date(2026, 10, 26), "KRW", ReadStatus.READ))

    def test_wrong_currency_422_and_bad_shapes_are_source_errors(self):
        for response in ((422, None), (404, None), (200, {"x": 1}), (200, [{"quote": "KRW", "date": "오늘", "rate": 1}]),
                         (200, [{"quote": "KRW", "date": "2026-10-26", "rate": -1}]), ConnectionError("끊김")):
            with self.subTest(response):
                with self.assertRaises(SourceError):
                    FrankfurterSource(fake(response)).fetch(Target("USD/KRW", "KRW"))

    def test_no_krw_row_means_empty(self):
        self.assertEqual(FrankfurterSource(fake((200, []))).fetch(Target("USD/KRW", "KRW")), [])


class Metalcharts(unittest.TestCase):
    def test_copper_and_aluminium_keep_their_different_units(self):
        source = MetalchartsSource(KEY, http_get=fake((200, METALS)))
        copper, aluminium = (source.fetch(t)[0] for t in source.targets())
        self.assertEqual((copper.unit, copper.value), ("USD/lb", Decimal("6.35029318")))
        self.assertEqual((aluminium.unit, aluminium.value, aluminium.as_of), ("USD/mt", Decimal("3000"), date(2026, 10, 26)))

    def test_one_call_serves_both_metals(self):
        calls = []
        source = MetalchartsSource(KEY, http_get=fake((200, METALS), calls))
        for target in source.targets():
            source.fetch(target)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1], {"Authorization": f"Bearer {KEY}"})

    def test_stale_flag_is_kept_for_the_screen_to_show(self):
        stale = json.loads(json.dumps(METALS))
        stale["data"]["HG"]["stale"] = True
        reading = MetalchartsSource(KEY, http_get=fake((200, stale))).fetch(Target("HG", ""))[0]
        self.assertTrue(reading.raw["stale"])

    def test_unknown_metal_is_empty_not_zero(self):
        self.assertEqual(MetalchartsSource(KEY, ["XX"], http_get=fake((200, METALS))).fetch(Target("XX", "")), [])

    def test_key_and_limit_errors_are_source_errors_without_the_key(self):
        for status in (401, 403, 429, 500):
            with self.subTest(status):
                with self.assertRaises(SourceError) as caught:
                    MetalchartsSource(KEY, http_get=fake((status, None))).fetch(Target("HG", ""))
                self.assertNotIn(KEY, caught.exception.reason)

    def test_bad_price_or_time_are_source_errors(self):
        for field, value in (("price", 0), ("price", "abc"), ("timestamp", "어제")):
            with self.subTest(field):
                broken = json.loads(json.dumps(METALS))
                broken["data"]["HG"][field] = value
                with self.assertRaises(SourceError):
                    MetalchartsSource(KEY, http_get=fake((200, broken))).fetch(Target("HG", ""))


BARS = {"success": True, "symbol": "HG", "currency": "USD", "unit": "lb", "exchange": "COMEX", "data": [
    {"timestamp": "2026-10-27T00:00:00.000Z", "price": 6.6, "open": 6.5, "high": 6.7, "low": 6.4, "close": 6.61, "volume": 0},
    {"timestamp": "2026-10-28T00:00:00.000Z", "price": 6.7, "open": 6.6, "high": 6.8, "low": 6.5, "close": 6.62, "volume": 0}]}


class FrankfurterHistory(unittest.TestCase):
    def test_a_window_asks_for_every_day_between_from_and_to(self):
        calls = []
        FrankfurterSource(fake((200, FX), calls), days=365, today=lambda: date(2026, 10, 28)).fetch(Target("USD/KRW", "KRW"))
        self.assertIn("from=2025-10-28&to=2026-10-28", calls[0][0])

    def test_without_a_window_it_asks_only_for_the_latest(self):
        calls = []
        FrankfurterSource(fake((200, FX), calls)).fetch(Target("USD/KRW", "KRW"))
        self.assertNotIn("from=", calls[0][0])

    def test_every_row_of_the_window_becomes_its_own_dated_reading(self):
        rows = [{"date": f"2026-10-{d}", "base": "USD", "quote": "KRW", "rate": 1300 + d} for d in (26, 27, 28)]
        readings = FrankfurterSource(fake((200, rows)), days=3).fetch(Target("USD/KRW", "KRW"))
        self.assertEqual([r.as_of.day for r in readings], [26, 27, 28])


class MetalchartsHistory(unittest.TestCase):
    def test_each_daily_bar_becomes_a_reading_using_the_close(self):
        readings = MetalchartsHistorySource(KEY, http_get=fake((200, BARS))).fetch(Target("HG", ""))
        self.assertEqual([(r.as_of, r.value, r.unit) for r in readings],
                         [(date(2026, 10, 27), Decimal("6.61"), "USD/lb"), (date(2026, 10, 28), Decimal("6.62"), "USD/lb")])

    def test_one_history_call_per_metal_with_the_range_and_daily_interval(self):
        calls = []
        source = MetalchartsHistorySource(KEY, http_get=fake((200, BARS), calls))
        for target in source.targets():
            source.fetch(target)
        self.assertEqual([c[0] for c in calls], [
            "https://api.metalcharts.org/v1/history/HG?range=1M&interval=1d",
            "https://api.metalcharts.org/v1/history/ALI?range=1M&interval=1d"])

    def test_plan_errors_and_bad_shapes_are_source_errors_without_the_key(self):
        for response in ((403, None), (429, None), (200, {"data": "x"}), (200, {"data": [{"close": 1}]}),
                         (200, {"data": [{"timestamp": "2026-10-28", "close": 0}]})):
            with self.subTest(response):
                with self.assertRaises(SourceError) as caught:
                    MetalchartsHistorySource(KEY, http_get=fake(response)).fetch(Target("HG", ""))
                self.assertNotIn(KEY, caught.exception.reason)


if __name__ == "__main__":
    unittest.main()
