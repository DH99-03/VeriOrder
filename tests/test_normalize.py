import json
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from vibecoding_project.domain.extraction_json import order_from_dict
from vibecoding_project.domain.normalize import (
    normalize_currency,
    normalize_order,
    parse_date,
    parse_decimal,
    parse_unit_price,
)

EXTRACTION_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "extraction"


def example(name: str):
    return order_from_dict(json.loads((EXTRACTION_DIR / name).read_text(encoding="utf-8")))


class ParseDecimalTest(unittest.TestCase):
    def test_plain_and_grouped_numbers(self):
        self.assertEqual(parse_decimal("50"), Decimal("50"))
        self.assertEqual(parse_decimal("1,200"), Decimal("1200"))
        self.assertEqual(parse_decimal("12.50"), Decimal("12.50"))
        self.assertEqual(parse_decimal(" 5.4 "), Decimal("5.4"))

    def test_trailing_unit_or_currency_word_is_ignored(self):
        self.assertEqual(parse_decimal("1,200원"), Decimal("1200"))
        self.assertEqual(parse_decimal("50kg"), Decimal("50"))
        self.assertEqual(parse_decimal("12.5 USD"), Decimal("12.5"))

    def test_leading_currency_symbol_is_ignored(self):
        self.assertEqual(parse_decimal("$12.50"), Decimal("12.50"))
        self.assertEqual(parse_decimal("₩1,200"), Decimal("1200"))

    def test_unreadable_values_give_none(self):
        for text in (None, "", "   ", "abc", "양파 10", "1,2,3", "1.200,50", "12..5", "10 20", "-5", "0x10"):
            with self.subTest(text):
                self.assertIsNone(parse_decimal(text))

    def test_zero_is_allowed(self):
        self.assertEqual(parse_decimal("0"), Decimal("0"))


class ParseUnitPriceTest(unittest.TestCase):
    def test_price_with_currency_hint(self):
        self.assertEqual(parse_unit_price("1,200원"), (Decimal("1200"), "KRW"))
        self.assertEqual(parse_unit_price("$12.50"), (Decimal("12.50"), "USD"))
        self.assertEqual(parse_unit_price("12.5 USD"), (Decimal("12.5"), "USD"))

    def test_man_won_is_multiplied_by_ten_thousand(self):
        self.assertEqual(parse_unit_price("50만원"), (Decimal("500000"), "KRW"))
        self.assertEqual(parse_unit_price("1.5만원/kg"), (Decimal("15000.0"), "KRW"))
        self.assertEqual(parse_unit_price("3,200원/kg"), (Decimal("3200"), "KRW"))

    def test_price_without_currency_hint(self):
        self.assertEqual(parse_unit_price("1200"), (Decimal("1200"), None))

    def test_unreadable_price(self):
        self.assertEqual(parse_unit_price("협의"), (None, None))
        self.assertEqual(parse_unit_price(None), (None, None))


class CurrencyTest(unittest.TestCase):
    def test_known_expressions(self):
        for text, code in (("원", "KRW"), ("KRW", "KRW"), ("₩", "KRW"), ("USD", "USD"), ("$", "USD"),
                           ("달러", "USD"), ("usd", "USD"), (" EUR ", "EUR"), ("€", "EUR")):
            with self.subTest(text):
                self.assertEqual(normalize_currency(text), code)

    def test_unknown_or_empty(self):
        for text in (None, "", "골드", "XYZ"):
            with self.subTest(text):
                self.assertIsNone(normalize_currency(text))


class ParseDateTest(unittest.TestCase):
    def test_supported_formats(self):
        for text in ("2026-10-30", "2026.10.30", "2026/10/30", "2026년 10월 30일", "2026-10-30 "):
            with self.subTest(text):
                self.assertEqual(parse_date(text), date(2026, 10, 30))

    def test_dates_without_year_or_invalid_dates_give_none(self):
        for text in (None, "", "5월 14일", "내일", "2026-02-30", "2026-13-01", "26-10-30"):
            with self.subTest(text):
                self.assertIsNone(parse_date(text))


class NormalizeOrderTest(unittest.TestCase):
    def test_normal_example(self):
        result = normalize_order(example("example_normal.json"))
        self.assertEqual(result.desired_date, date(2026, 10, 30))
        self.assertEqual(result.currency, "KRW")
        onion, leek = result.lines
        self.assertEqual((onion.quantity, onion.unit, onion.unit_price), (Decimal("100"), "kg", Decimal("1200")))
        self.assertEqual(onion.price_currency, "KRW")
        self.assertEqual(onion.ambiguous_fields, ())
        self.assertIsNone(leek.unit_price)
        self.assertEqual(leek.ambiguous_fields, ("unit_price",))

    def test_missing_unit_is_listed_not_filled(self):
        result = normalize_order(example("example_missing_unit.json"))
        line, = result.lines
        self.assertIsNone(line.unit)
        self.assertIn("unit", line.ambiguous_fields)
        self.assertEqual(result.header_ambiguous_fields, ("po_number", "ship_to", "desired_date", "currency"))

    def test_excel_usd_example_keeps_ambiguous_flag(self):
        result = normalize_order(example("example_excel_usd.json"))
        self.assertEqual(result.currency, "USD")
        self.assertEqual(result.lines[0].unit_price, Decimal("5.4"))
        self.assertTrue(result.needs_review)

    def test_unparseable_number_is_flagged_not_dropped(self):
        order = example("example_normal.json")
        data = json.loads((EXTRACTION_DIR / "example_normal.json").read_text(encoding="utf-8"))
        data["lines"][0]["quantity"]["value"] = "많이"
        result = normalize_order(order_from_dict(data))
        self.assertIsNone(result.lines[0].quantity)
        self.assertIn("quantity", result.lines[0].ambiguous_fields)
        self.assertTrue(result.needs_review)
        self.assertIsNotNone(order)

    def test_fully_clean_order_needs_no_review(self):
        data = json.loads((EXTRACTION_DIR / "example_normal.json").read_text(encoding="utf-8"))
        data["lines"][1]["unit_price"] = {
            "value": "2,500원",
            "source": {"kind": "body", "location": "5번째 문장"},
            "ambiguous": False,
        }
        self.assertFalse(normalize_order(order_from_dict(data)).needs_review)


if __name__ == "__main__":
    unittest.main()
