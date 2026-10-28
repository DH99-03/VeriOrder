import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from vibecoding_project.domain.market import (
    MarketReading,
    MarketValueError,
    ReadStatus,
    StoredReading,
    describe,
)

BASE = datetime(2026, 10, 28, 1, 0, tzinfo=timezone.utc)


def reading(day, status=ReadStatus.READ, value="1253", hours=None):
    """day는 기준일. 받은 시각은 기본이 기준일 다음 날 아침이고, hours를 주면 BASE에서 그만큼 지난 때로 정한다."""
    amount = Decimal(value) if status is ReadStatus.READ else None
    fetched = BASE + (timedelta(days=day - 27) if hours is None else timedelta(hours=hours))
    return StoredReading(MarketReading("kamis", "245:00:04", date(2026, 10, day), status, amount, "원/kg"), fetched)


class ReadingRules(unittest.TestCase):
    def test_zero_or_negative_or_missing_value_cannot_be_a_read_value(self):
        for value in (Decimal(0), Decimal(-1), None):
            with self.subTest(value):
                with self.assertRaises(MarketValueError):
                    MarketReading("kamis", "x", date(2026, 10, 28), ReadStatus.READ, value, "원/kg")

    def test_failed_or_empty_reading_cannot_carry_a_value(self):
        for status in (ReadStatus.FAILED, ReadStatus.EMPTY):
            with self.subTest(status):
                with self.assertRaises(MarketValueError):
                    MarketReading("kamis", "x", date(2026, 10, 28), status, Decimal(5), "원/kg")


class ShownResult(unittest.TestCase):
    def test_newest_read_shows_value_with_as_of_and_received_time(self):
        shown = describe([reading(26), reading(27, value="1260")])
        self.assertEqual((shown.kind, shown.value, shown.as_of, shown.fetched_at),
                         (ReadStatus.READ, Decimal("1260"), date(2026, 10, 27), BASE))

    def test_no_rows_means_no_data_not_zero(self):
        shown = describe([])
        self.assertEqual((shown.kind, shown.value, shown.message), (ReadStatus.EMPTY, None, "자료가 없습니다"))

    def test_latest_attempt_empty_means_no_data_even_if_older_values_exist(self):
        shown = describe([reading(26), reading(27, ReadStatus.EMPTY)])
        self.assertEqual((shown.kind, shown.value, shown.message), (ReadStatus.EMPTY, None, "자료가 없습니다"))

    def test_latest_attempt_failed_shows_last_value_and_says_it_could_not_be_read(self):
        shown = describe([reading(25, value="1200"), reading(26, value="1253"), reading(27, ReadStatus.FAILED)])
        self.assertEqual((shown.kind, shown.value, shown.as_of, shown.message),
                         (ReadStatus.FAILED, Decimal("1253"), date(2026, 10, 26), "못 읽었습니다"))

    def test_failed_with_no_earlier_value_shows_no_value(self):
        shown = describe([reading(27, ReadStatus.FAILED)])
        self.assertEqual((shown.kind, shown.value, shown.message), (ReadStatus.FAILED, None, "못 읽었습니다"))

    def test_a_later_successful_run_clears_an_old_failure_even_though_the_failure_has_a_later_date(self):
        # 실제로 겪은 경우: 실패는 오늘(28일) 날짜로 남고, 이후 성공한 수집은 전날(27일)까지만 받아 온다
        failed_today = reading(28, ReadStatus.FAILED, hours=0)
        later_success = [reading(26, value="1253", hours=5), reading(27, value="1260", hours=5)]
        shown = describe([failed_today, *later_success])
        self.assertEqual((shown.kind, shown.value, shown.as_of), (ReadStatus.READ, Decimal("1260"), date(2026, 10, 27)))

    def test_a_failure_after_a_success_is_shown_again_as_not_read(self):
        shown = describe([reading(26, value="1253"), reading(27, value="1260"), reading(28, ReadStatus.FAILED, hours=5)])
        self.assertEqual((shown.kind, shown.value), (ReadStatus.FAILED, Decimal("1260")))

    def test_order_of_input_does_not_matter(self):
        rows = [reading(27, ReadStatus.FAILED), reading(25, value="1200"), reading(26, value="1253")]
        self.assertEqual(describe(rows), describe(list(reversed(rows))))


if __name__ == "__main__":
    unittest.main()
