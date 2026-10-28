import unittest
from datetime import date
from decimal import Decimal

from tests.test_validation import CATALOG, SETTINGS
from vibecoding_project.domain.catalog import CompanySettings
from vibecoding_project.domain.order_items import ConfirmedLine, items_from_confirmed
from vibecoding_project.domain.orders import OrderValidationError
from vibecoding_project.domain.validation import FxRate

D = Decimal
PRODUCTS = {p.id: p for p in CATALOG.products}


def build(lines, settings=SETTINGS, currency="KRW", fx=None):
    return items_from_confirmed(lines, PRODUCTS, settings, currency, fx)


class ItemsFromConfirmedTest(unittest.TestCase):
    def test_server_computes_base_quantity_and_krw_price_from_the_confirmed_values(self):
        (item,) = build([ConfirmedLine("P001", D("3"), "박스", D("24000"), "KRW")])  # 1박스=20kg
        self.assertEqual((item.base_quantity, item.unit_price, item.unit_price_krw), (D("60"), D("24000"), D("24000")))
        self.assertEqual((item.product_id, item.quantity, item.unit), ("P001", D("3"), "박스"))
        self.assertEqual(item.checks, {})

    def test_issues_that_the_clerk_confirmed_anyway_are_kept_as_checks(self):
        (item,) = build([ConfirmedLine("P001", D("10"), "kg", D("5000"), "KRW")])  # 허용 오차 밖
        self.assertEqual(list(item.checks), ["price_out_of_tolerance"])
        self.assertTrue(next(iter(item.checks.values())))  # 안내 문장이 함께 남는다

    def test_missing_price_is_allowed_and_stays_none(self):
        (item,) = build([ConfirmedLine("P001", D("10"), "kg", None, None)])
        self.assertEqual((item.unit_price, item.unit_price_krw, item.base_quantity), (None, None, D("10")))
        self.assertEqual(list(item.checks), ["price_missing"])

    def test_foreign_price_keeps_the_rate_and_its_date(self):
        fx = FxRate("USD", D("1400"), date(2026, 10, 30))
        (item,) = build([ConfirmedLine("P005", D("200"), "kg", D("5.4"), "USD")], currency="USD", fx=fx)
        self.assertEqual((item.unit_price_krw, item.fx_rate, item.fx_as_of), (D("7560.0"), D("1400"), date(2026, 10, 30)))

    def test_unset_tolerance_is_recorded_not_blocking(self):
        (item,) = build([ConfirmedLine("P001", D("10"), "kg", D("1200"), "KRW")], settings=CompanySettings(None))
        self.assertEqual(list(item.checks), ["tolerance_unset"])

    def test_unknown_product_is_refused_with_the_line_number(self):
        with self.assertRaises(OrderValidationError) as caught:
            build([ConfirmedLine("P001", D("1"), "kg", D("1200"), "KRW"), ConfirmedLine("NOPE", D("1"), "kg", None, None)])
        self.assertIn("항목 2", str(caught.exception))

    def test_quantity_that_cannot_be_converted_is_refused(self):
        for unit in (None, "포대"):
            with self.subTest(unit):
                with self.assertRaises(OrderValidationError) as caught:
                    build([ConfirmedLine("P001", D("1"), unit, D("1200"), "KRW")])
                self.assertIn("해결", str(caught.exception))

    def test_empty_list_is_refused(self):
        with self.assertRaises(OrderValidationError):
            build([])


if __name__ == "__main__":
    unittest.main()
