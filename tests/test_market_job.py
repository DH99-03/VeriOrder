import json
import re
import unittest
from datetime import date
from pathlib import Path

from vibecoding_project.adapters.market_job import Prefetched, build_sources, is_authorized, kamis_targets, run_collection
from vibecoding_project.adapters.memory_market_store import MemoryMarketStore
from vibecoding_project.adapters.supabase_rest import SupabaseRest
from vibecoding_project.domain.market_collect import SourceError, Target

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
KAMIS = json.loads((FIXTURES / "kamis/wholesale_onion_seoul.json").read_text(encoding="utf-8"))
FX = json.loads((FIXTURES / "fx/usd_krw_normal.json").read_text(encoding="utf-8"))
METALS = json.loads((FIXTURES / "prices/metals_normal.json").read_text(encoding="utf-8"))
SETTINGS = {"NEXT_PUBLIC_SUPABASE_URL": "https://example.supabase.co", "SUPABASE_SERVICE_ROLE_KEY": "sb_secret_X",
            "KAMIS_CERT_KEY": "KAMIS-K", "KAMIS_CERT_ID": "KAMIS-I", "METALCHARTS_API_KEY": "METAL-K"}
MAP_ROWS = [{"item_code": "245:00:04", "market_unit": "kg"}, {"item_code": "245:00:04", "market_unit": "kg"},
            {"item_code": "246:00:04", "market_unit": "kg"}]


def rest(rows=MAP_ROWS):
    return SupabaseRest("https://example.supabase.co", "sb_secret_X", transport=lambda *a: (200, rows))


def http_get(url, headers):
    if "frankfurter" in url:
        return 200, FX
    if "metalcharts" in url:
        return 200, METALS
    return 200, KAMIS


class CronAuth(unittest.TestCase):
    def test_only_the_exact_bearer_secret_passes(self):
        self.assertTrue(is_authorized("Bearer abc", "abc"))
        for header, secret in (("Bearer abd", "abc"), ("abc", "abc"), (None, "abc"), ("", "abc"), ("Bearer abc", "abc ")):
            with self.subTest((header, secret)):
                self.assertFalse(is_authorized(header, secret))

    def test_without_a_configured_secret_nobody_passes_even_with_an_empty_header(self):
        for secret in (None, ""):
            for header in (None, "", "Bearer ", "Bearer"):
                with self.subTest((secret, header)):
                    self.assertFalse(is_authorized(header, secret))


class Build(unittest.TestCase):
    def test_same_code_used_by_several_products_is_collected_once(self):
        self.assertEqual([t.item_code for t in kamis_targets(rest())], ["245:00:04", "246:00:04"])
        self.assertEqual(kamis_targets(rest())[0].unit, "원/kg")

    def test_sources_without_settings_are_skipped_and_reported(self):
        sources, skipped = build_sources({}.get, rest())
        self.assertEqual(([s.name for s in sources], skipped), (["frankfurter"], ["metalcharts", "kamis"]))

    def test_kamis_needs_both_the_key_and_the_id(self):
        partial = {"KAMIS_CERT_KEY": "k", "METALCHARTS_API_KEY": "m"}
        sources, skipped = build_sources(partial.get, rest())
        self.assertEqual(([s.name for s in sources], skipped), (["frankfurter", "metalcharts"], ["kamis"]))


class FakeSource:
    name = "fake"

    def __init__(self, behaviours):
        self.behaviours, self.calls = behaviours, []

    def targets(self):
        return [Target(code, "원/kg") for code in self.behaviours]

    def fetch(self, target):
        self.calls.append(target.item_code)
        behaviour = self.behaviours[target.item_code]
        if isinstance(behaviour, Exception):
            raise behaviour
        return behaviour


class PrefetchedSource(unittest.TestCase):
    def test_nothing_is_fetched_until_it_is_used(self):
        inner = FakeSource({"a": []})
        Prefetched(inner)
        self.assertEqual(inner.calls, [])

    def test_every_item_is_fetched_once_and_returned_in_the_original_order(self):
        codes = [f"c{i}" for i in range(9)]
        inner = FakeSource({c: [] for c in codes})
        source = Prefetched(inner)
        self.assertEqual([t.item_code for t in source.targets()], codes)
        for target in source.targets():
            self.assertEqual(source.fetch(target), [])
        self.assertEqual(sorted(inner.calls), sorted(codes))

    def test_a_source_error_is_replayed_for_that_item_only(self):
        source = Prefetched(FakeSource({"a": SourceError("인증 실패"), "b": []}))
        with self.assertRaisesRegex(SourceError, "인증 실패"):
            source.fetch(Target("a", ""))
        self.assertEqual(source.fetch(Target("b", "")), [])

    def test_an_unexpected_error_becomes_a_source_error_without_its_text(self):
        source = Prefetched(FakeSource({"a": RuntimeError("비밀 SECRET-1 이 들어 있는 문구")}))
        with self.assertRaises(SourceError) as caught:
            source.fetch(Target("a", ""))
        self.assertNotIn("SECRET-1", caught.exception.reason)


class History(unittest.TestCase):
    def test_history_mode_asks_for_the_long_windows_of_each_source(self):
        urls = []

        def spy(url, headers):
            urls.append(url)
            return http_get(url, headers)

        run_collection(SETTINGS.get, store=MemoryMarketStore(), http_get=spy, rest=rest(), history=True)
        kamis = next(u for u in urls if "kamis.or.kr" in u)
        self.assertIn("from=", next(u for u in urls if "frankfurter" in u))
        self.assertIn("/v1/history/HG?range=1M", next(u for u in urls if "metalcharts" in u))
        self.assertRegex(kamis, r"p_startday=\d{4}-\d{2}-\d{2}")
        start = date.fromisoformat(re.search(r"p_startday=([\d-]+)", kamis).group(1))
        end = date.fromisoformat(re.search(r"p_endday=([\d-]+)", kamis).group(1))
        self.assertEqual((end - start).days, 90)  # 365일이 아니라 90일(기준가 3일과 추이 30점에 충분)

    def test_only_calls_the_named_sources_and_nothing_else(self):
        urls = []

        def spy(url, headers):
            urls.append(url)
            return http_get(url, headers)

        result = run_collection(SETTINGS.get, store=MemoryMarketStore(), http_get=spy, rest=rest(), history=True, only={"kamis"})
        self.assertTrue(urls and all("kamis.or.kr" in u for u in urls))
        self.assertEqual(result["saved"], 10)  # 환율·금속을 부르지 않아 KAMIS 2품목의 5일치만

    def test_normal_mode_still_asks_for_the_latest_only(self):
        urls = []

        def spy(url, headers):
            urls.append(url)
            return http_get(url, headers)

        run_collection(SETTINGS.get, store=MemoryMarketStore(), http_get=spy, rest=rest())
        self.assertTrue(any(u.endswith("/v1/prices") for u in urls))
        self.assertFalse(any("from=" in u for u in urls if "frankfurter" in u))


class Run(unittest.TestCase):
    def test_one_run_collects_all_three_sources_and_saves_each_item(self):
        store = MemoryMarketStore()
        result = run_collection(SETTINGS.get, store=store, http_get=http_get, rest=rest())
        # 환율 1 + 금속 2 + KAMIS 2품목 x 5일 = 13줄
        self.assertEqual(result, {"saved": 13, "empty": 0, "failed": [], "skipped": []})
        self.assertEqual(len(store.history("kamis", "245:00:04")), 5)
        self.assertEqual(len(store.history("frankfurter", "USD/KRW")), 1)

    def test_a_failing_source_is_reported_and_the_others_are_still_saved(self):
        def flaky(url, headers):
            return (500, None) if "metalcharts" in url else http_get(url, headers)

        result = run_collection(SETTINGS.get, store=MemoryMarketStore(), http_get=flaky, rest=rest())
        self.assertEqual(sorted(result["failed"]), ["metalcharts:ALI", "metalcharts:HG"])
        self.assertEqual(result["saved"], 11)

    def test_summary_never_contains_any_secret(self):
        result = json.dumps(run_collection(SETTINGS.get, store=MemoryMarketStore(), http_get=http_get, rest=rest()))
        for secret in ("sb_secret_X", "KAMIS-K", "KAMIS-I", "METAL-K"):
            self.assertNotIn(secret, result)

    def test_missing_database_settings_stop_the_run_without_leaking_values(self):
        with self.assertRaises(RuntimeError) as caught:
            run_collection({"KAMIS_CERT_KEY": "KAMIS-K"}.get, store=MemoryMarketStore(), http_get=http_get)
        self.assertNotIn("KAMIS-K", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
