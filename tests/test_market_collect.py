import unittest
from datetime import date, datetime, timezone
from decimal import Decimal

from vibecoding_project.adapters.memory_market_store import MemoryMarketStore
from vibecoding_project.domain.market import MarketReading, ReadStatus, describe
from vibecoding_project.domain.market_collect import SourceError, Target, collect

TODAY = date(2026, 10, 28)
NOW = lambda: datetime(2026, 10, 28, 1, 0, tzinfo=timezone.utc)  # noqa: E731


def read(code, day, value, source="kamis"):
    return MarketReading(source, code, date(2026, 10, day), ReadStatus.READ, Decimal(value), "원/kg")


class FakeSource:
    def __init__(self, name, results):
        self.name, self.results, self.calls = name, results, []

    def targets(self):
        return [Target(code, "원/kg") for code in self.results]

    def fetch(self, target):
        self.calls.append(target.item_code)
        result = self.results[target.item_code]
        if isinstance(result, Exception):
            raise result
        return result


class Collect(unittest.TestCase):
    def setUp(self):
        self.store = MemoryMarketStore(now=NOW)

    def test_values_are_saved_with_their_own_dates_and_received_time(self):
        source = FakeSource("kamis", {"a": [read("a", 26, "1253"), read("a", 27, "1260")]})
        report = collect([source], self.store, today=TODAY)
        self.assertEqual(report.saved, 2)
        self.assertEqual([s.reading.as_of for s in self.store.history("kamis", "a")], [date(2026, 10, 26), date(2026, 10, 27)])
        self.assertEqual(self.store.history("kamis", "a")[0].fetched_at, NOW())

    def test_no_values_is_saved_as_empty_not_zero(self):
        collect([FakeSource("kamis", {"a": []})], self.store, today=TODAY)
        shown = describe(self.store.history("kamis", "a"))
        self.assertEqual((shown.kind, shown.value), (ReadStatus.EMPTY, None))

    def test_failure_keeps_the_last_value_and_marks_it_not_read(self):
        collect([FakeSource("kamis", {"a": [read("a", 27, "1253")]})], self.store, today=date(2026, 10, 27))
        report = collect([FakeSource("kamis", {"a": SourceError("인증 실패")})], self.store, today=TODAY)
        shown = describe(self.store.history("kamis", "a"))
        self.assertEqual((shown.kind, shown.value, shown.message), (ReadStatus.FAILED, Decimal("1253"), "못 읽었습니다"))
        self.assertEqual(report.failed, ["kamis:a"])

    def test_one_failure_does_not_stop_the_other_items_or_sources(self):
        bad = FakeSource("kamis", {"a": SourceError("연결 실패"), "b": [read("b", 27, "2800")]})
        good = FakeSource("frankfurter", {"USD/KRW": [read("USD/KRW", 27, "1324", "frankfurter")]})
        report = collect([bad, good], self.store, today=TODAY)
        self.assertEqual((report.saved, report.failed), (2, ["kamis:a"]))
        self.assertEqual(bad.calls, ["a", "b"])

    def test_failure_row_carries_the_reason_but_nothing_secret(self):
        collect([FakeSource("kamis", {"a": SourceError("인증 실패")})], self.store, today=TODAY)
        row = self.store.history("kamis", "a")[0].reading
        self.assertEqual((row.status, row.as_of, row.raw), (ReadStatus.FAILED, TODAY, {"reason": "인증 실패"}))

    def test_a_failed_run_after_a_read_on_the_same_day_does_not_erase_it(self):
        collect([FakeSource("kamis", {"a": [read("a", 28, "1253")]})], self.store, today=TODAY)
        collect([FakeSource("kamis", {"a": SourceError("연결 실패")})], self.store, today=TODAY)
        row = self.store.history("kamis", "a")[0].reading
        self.assertEqual((row.status, row.value), (ReadStatus.READ, Decimal("1253")))

    def test_a_read_after_a_failure_on_the_same_day_replaces_it(self):
        collect([FakeSource("kamis", {"a": SourceError("연결 실패")})], self.store, today=TODAY)
        collect([FakeSource("kamis", {"a": [read("a", 28, "1253")]})], self.store, today=TODAY)
        self.assertEqual(self.store.history("kamis", "a")[0].reading.status, ReadStatus.READ)

    def test_same_date_twice_keeps_one_row_with_the_latest_value(self):
        source = FakeSource("kamis", {"a": [read("a", 27, "1253"), read("a", 27, "1260")]})
        collect([source], self.store, today=TODAY)
        rows = self.store.history("kamis", "a")
        self.assertEqual((len(rows), rows[0].reading.value), (1, Decimal("1260")))


if __name__ == "__main__":
    unittest.main()
