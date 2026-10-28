import json
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from vibecoding_project.adapters.kamis_source import KamisSource
from vibecoding_project.domain.market import ReadStatus
from vibecoding_project.domain.market_collect import SourceError, Target

FIXTURE = json.loads((Path(__file__).resolve().parents[1] / "fixtures/kamis/wholesale_onion_seoul.json").read_text(encoding="utf-8"))
TARGET = Target("245:00:04", "원/kg")
KEY, ID = "SECRET-KEY-123", "SECRET-ID-456"


def source(response, calls=None, **options):
    def http_get(url, headers):
        if calls is not None:
            calls.append(url)
        if isinstance(response, Exception):
            raise response
        return response

    return KamisSource([TARGET], KEY, ID, http_get=http_get, today=lambda: date(2026, 10, 28), **options)


def body(rows=None, code="000"):
    return {"condition": {}, "data": {"error_code": code, "item": rows or []}}


def row(county="서울", market="가락도매", day="10/27", price="1,253", year="2026"):
    return {"itemname": "양파", "kindname": "양파(1kg)", "countyname": county, "marketname": market,
            "yyyy": year, "regday": day, "price": price}


class ParseRealResponse(unittest.TestCase):
    def test_only_market_rows_are_used_not_average_or_normal_year_rows(self):
        readings = source((200, FIXTURE)).fetch(TARGET)
        self.assertEqual([r.as_of for r in readings],
                         [date(2026, 10, d) for d in (21, 22, 23, 26, 27)])  # 주말(24·25일)은 줄이 없다
        self.assertTrue(all(r.status is ReadStatus.READ and r.raw["market"] == "가락도매" for r in readings))

    def test_price_with_comma_becomes_a_number_in_won_per_kg(self):
        first = source((200, FIXTURE)).fetch(TARGET)[0]
        self.assertEqual((first.value, first.unit, first.source, first.item_code), (Decimal("1253"), "원/kg", "kamis", "245:00:04"))

    def test_request_asks_for_one_region_kg_unit_and_the_window(self):
        calls = []
        source((200, FIXTURE), calls).fetch(TARGET)
        url = calls[0]
        for part in ("p_countrycode=1101", "p_convert_kg_yn=Y", "p_itemcode=245", "p_kindcode=00",
                     "p_productrankcode=04", "p_startday=2026-10-21", "p_endday=2026-10-28", "https://"):
            self.assertIn(part, url)


class RowRules(unittest.TestCase):
    def test_same_day_in_several_markets_prefers_the_main_market(self):
        rows = [row(market="중부", price="1,300"), row(market="가락도매", price="1,253")]
        self.assertEqual(source((200, body(rows))).fetch(TARGET)[0].value, Decimal("1253"))

    def test_same_day_without_the_main_market_uses_the_first_row(self):
        rows = [row(market="중부", price="1,300"), row(market="터미날", price="1,100")]
        self.assertEqual(source((200, body(rows))).fetch(TARGET)[0].value, Decimal("1300"))

    def test_rows_of_other_regions_are_ignored(self):
        self.assertEqual(source((200, body([row(county="부산", market="부산")]))).fetch(TARGET), [])

    def test_bad_price_becomes_a_failed_row_for_that_day_not_a_value(self):
        for price in ("-5", "0", "abc", None, ""):
            with self.subTest(price):
                reading = source((200, body([row(price=price)]))).fetch(TARGET)[0]
                self.assertEqual((reading.status, reading.value, reading.as_of), (ReadStatus.FAILED, None, date(2026, 10, 27)))

    def test_row_with_unreadable_date_is_skipped(self):
        self.assertEqual(source((200, body([row(day="오늘")]))).fetch(TARGET), [])


class ErrorsAndEmpty(unittest.TestCase):
    def test_no_data_code_means_empty_list_not_zero(self):
        self.assertEqual(source((200, body(code="001"))).fetch(TARGET), [])

    def test_no_data_code_given_as_a_plain_string_is_also_empty(self):
        self.assertEqual(source((200, {"data": "001"})).fetch(TARGET), [])

    def test_auth_and_parameter_errors_are_source_errors(self):
        for code, text in (("900", "인증"), ("200", "요청 변수")):
            with self.subTest(code):
                with self.assertRaisesRegex(SourceError, text):
                    source((200, body(code=code))).fetch(TARGET)

    def test_unknown_code_http_error_unreadable_body_and_no_connection_are_source_errors(self):
        for response in ((200, body(code="777")), (500, None), (200, None), ConnectionError("연결 끊김")):
            with self.subTest(response):
                with self.assertRaises(SourceError):
                    source(response).fetch(TARGET)

    def test_error_messages_never_contain_the_key_or_id_or_url(self):
        for response in (ConnectionError(f"실패 {KEY} {ID}"), (200, body(code="900")), (500, None)):
            with self.subTest(response):
                with self.assertRaises(SourceError) as caught:
                    source(response).fetch(TARGET)
                self.assertNotIn(KEY, caught.exception.reason)
                self.assertNotIn(ID, caught.exception.reason)
                self.assertNotIn(KEY, repr(caught.exception.__cause__))

    def test_saved_raw_never_contains_the_response_that_echoes_the_key(self):
        for reading in source((200, FIXTURE)).fetch(TARGET):
            self.assertEqual(set(reading.raw), {"market", "kind"})

    def test_only_the_five_wholesale_regions_are_accepted(self):
        with self.assertRaises(ValueError):
            source((200, FIXTURE), region="3911")


if __name__ == "__main__":
    unittest.main()
