import json
import unittest
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path

from vibecoding_project.adapters.catalog_json import load_catalog
from vibecoding_project.domain.catalog import CompanySettings
from vibecoding_project.domain.extraction_json import order_from_dict
from vibecoding_project.domain.matching import match_product
from vibecoding_project.domain.normalize import NormalizedLine, normalize_order
from vibecoding_project.domain.validation import FxRate, IssueCode, validate_line, validate_lines

ROOT = Path(__file__).resolve().parents[1] / "fixtures"
CATALOG = load_catalog(ROOT / "catalog" / "products.json", ROOT / "catalog" / "customers.json")
PRODUCTS = {p.id: p for p in CATALOG.products}
SETTINGS = CompanySettings(tolerance_pct=Decimal("10"))
D = Decimal


def line(qty, unit, price, currency="KRW") -> NormalizedLine:
    return NormalizedLine("x", None if qty is None else D(str(qty)), unit,
                          None if price is None else D(str(price)), currency if price is not None else None, ())


def codes(check) -> set[IssueCode]:
    return {issue.code for issue in check.issues}


class ConversionTest(unittest.TestCase):
    def test_base_quantity_and_price_per_base_unit(self):
        check = validate_line(line(100, "kg", 1200), PRODUCTS["P001"], SETTINGS, "KRW", None)
        self.assertEqual(check.base_quantity, D("100"))
        self.assertEqual(check.unit_price_per_base_krw, D("1200"))
        self.assertEqual(check.deviation_pct, D("0"))
        self.assertTrue(check.ok)

    def test_package_unit_converts_quantity_and_price(self):
        check = validate_line(line(3, "박스", 24000), PRODUCTS["P001"], SETTINGS, "KRW", None)  # 1박스=20kg
        self.assertEqual(check.base_quantity, D("60"))
        self.assertEqual(check.unit_price_per_base_krw, D("1200"))
        self.assertTrue(check.ok)

    def test_base_unit_other_than_kg(self):
        check = validate_line(line(2, "판", 6900), PRODUCTS["P018"], SETTINGS, "KRW", None)  # 계란 1판=30개
        self.assertEqual(check.base_quantity, D("60"))
        self.assertEqual(check.unit_price_per_base_krw, D("230"))
        self.assertTrue(check.ok)


class ToleranceTest(unittest.TestCase):
    def check(self, price, tolerance="10"):
        settings = CompanySettings(tolerance_pct=D(tolerance))
        return validate_line(line(10, "kg", price), PRODUCTS["P001"], settings, "KRW", None)

    def test_exactly_on_the_boundary_is_normal(self):
        self.assertTrue(self.check(1320).ok)  # +10.00%
        self.assertTrue(self.check(1080).ok)  # -10.00%

    def test_just_outside_the_boundary_is_flagged_with_evidence(self):
        for price in (1321, 1079):
            with self.subTest(price):
                check = self.check(price)
                self.assertEqual(codes(check), {IssueCode.PRICE_OUT_OF_TOLERANCE})
                evidence = check.issues[0].evidence
                self.assertEqual(evidence["contract_price"], "1200")
                self.assertEqual(evidence["tolerance_pct"], "10")
                self.assertEqual(evidence["unit_price_per_base_krw"], str(price))

    def test_decimal_tolerance(self):
        self.assertTrue(self.check(1206, "0.5").ok)
        self.assertEqual(codes(self.check(1207, "0.5")), {IssueCode.PRICE_OUT_OF_TOLERANCE})

    def test_boundary_with_a_package_unit(self):
        # 계약 1200, 1망=15kg: 19800원/망 = 1320/kg 이 되는 경계(+10%)
        check = validate_line(line(1, "망", 19800), PRODUCTS["P001"], SETTINGS, "KRW", None)
        self.assertTrue(check.ok)
        check = validate_line(line(3, "망", 19800 + 3), PRODUCTS["P001"], SETTINGS, "KRW", None)
        self.assertEqual(codes(check), {IssueCode.PRICE_OUT_OF_TOLERANCE})


class ToleranceUnsetTest(unittest.TestCase):
    """회사 설정의 허용 오차가 비어 있으면(미설정) 단가를 비교할 수 없다. 조용히 통과시키지 않는다."""

    UNSET = CompanySettings(tolerance_pct=None)

    def test_unset_tolerance_is_flagged_but_the_numbers_are_still_computed(self):
        check = validate_line(line(10, "kg", 5000), PRODUCTS["P001"], self.UNSET, "KRW", None)
        self.assertEqual(codes(check), {IssueCode.TOLERANCE_UNSET})
        self.assertEqual((check.base_quantity, check.unit_price_per_base_krw), (D("10"), D("5000")))
        self.assertFalse(check.ok)
        self.assertIn("허용 오차", check.issues[0].message)

    def test_nothing_to_flag_when_there_is_no_price_to_compare(self):
        check = validate_line(line(10, "kg", None), PRODUCTS["P001"], self.UNSET, "KRW", None)
        self.assertEqual(codes(check), {IssueCode.PRICE_MISSING})


class ContractPriceMissingTest(unittest.TestCase):
    """기준(계약) 단가가 없는 상품은 단가를 비교하지 못한다. 조용히 통과시키지도, 지어낸 값으로 비교하지도 않는다."""

    NO_PRICE = replace(PRODUCTS["P001"], contract_price=None)

    def test_price_cannot_be_compared_and_is_flagged_while_quantity_is_still_computed(self):
        check = validate_line(line(10, "kg", 5000), self.NO_PRICE, SETTINGS, "KRW", None)
        self.assertEqual(codes(check), {IssueCode.CONTRACT_PRICE_MISSING})
        self.assertEqual((check.base_quantity, check.unit_price_per_base_krw, check.deviation_pct), (D("10"), D("5000"), None))
        self.assertFalse(check.ok)
        self.assertIn("기준(계약) 단가가 없어", check.issues[0].message)

    def test_an_order_without_a_price_does_not_add_the_missing_contract_price_issue(self):
        check = validate_line(line(10, "kg", None), self.NO_PRICE, SETTINGS, "KRW", None)
        self.assertEqual(codes(check), {IssueCode.PRICE_MISSING})


class MissingAndUnknownTest(unittest.TestCase):
    def test_missing_unit_is_flagged_not_filled(self):
        check = validate_line(line(10, None, None), PRODUCTS["P001"], SETTINGS, "KRW", None)
        self.assertEqual(codes(check), {IssueCode.UNIT_MISSING, IssueCode.PRICE_MISSING})
        self.assertIsNone(check.base_quantity)

    def test_unknown_unit_lists_the_known_ones(self):
        check = validate_line(line(5, "포대", 1200), PRODUCTS["P001"], SETTINGS, "KRW", None)
        self.assertIn(IssueCode.UNIT_UNKNOWN, codes(check))
        unknown = next(i for i in check.issues if i.code is IssueCode.UNIT_UNKNOWN)
        self.assertEqual(unknown.evidence["known_units"], "kg, 망, 박스")
        self.assertIsNone(check.base_quantity)
        self.assertIsNone(check.deviation_pct)

    def test_quantity_missing_or_not_positive(self):
        self.assertIn(IssueCode.QUANTITY_MISSING, codes(validate_line(line(None, "kg", 1200), PRODUCTS["P001"], SETTINGS, "KRW", None)))
        self.assertIn(IssueCode.QUANTITY_NOT_POSITIVE, codes(validate_line(line(0, "kg", 1200), PRODUCTS["P001"], SETTINGS, "KRW", None)))

    def test_quantity_limit_is_checked_only_when_configured(self):
        big = line(100, "박스", 24000)  # 2000kg
        self.assertNotIn(IssueCode.QUANTITY_TOO_LARGE, codes(validate_line(big, PRODUCTS["P001"], SETTINGS, "KRW", None)))
        limited = CompanySettings(tolerance_pct=D("10"), max_base_quantity=D("1000"))
        self.assertIn(IssueCode.QUANTITY_TOO_LARGE, codes(validate_line(big, PRODUCTS["P001"], limited, "KRW", None)))

    def test_unmatched_product_is_flagged_and_price_is_not_compared(self):
        check = validate_line(line(10, "kg", 99999), None, SETTINGS, "KRW", None)
        self.assertEqual(codes(check), {IssueCode.PRODUCT_UNMATCHED})
        self.assertIsNone(check.deviation_pct)


class ForeignCurrencyTest(unittest.TestCase):
    FX = FxRate("USD", D("1400"), date(2026, 10, 30))

    def test_usd_price_is_converted_with_the_given_rate(self):
        check = validate_line(line(200, "kg", "5.4", "USD"), PRODUCTS["P005"], SETTINGS, "USD", self.FX)  # 5.4*1400=7560
        self.assertEqual(check.unit_price_per_base_krw, D("7560.0"))
        self.assertEqual(check.fx_as_of, date(2026, 10, 30))
        self.assertTrue(check.ok)

    def test_no_rate_means_no_comparison(self):
        check = validate_line(line(200, "kg", "5.4", "USD"), PRODUCTS["P005"], SETTINGS, "USD", None)
        self.assertEqual(codes(check), {IssueCode.FX_MISSING})
        self.assertIsNone(check.unit_price_per_base_krw)

    def test_rate_for_another_currency_is_not_used(self):
        wrong = FxRate("EUR", D("1500"), date(2026, 10, 30))
        check = validate_line(line(200, "kg", "5.4", "USD"), PRODUCTS["P005"], SETTINGS, "USD", wrong)
        self.assertEqual(codes(check), {IssueCode.FX_MISSING})

    def test_unknown_currency_is_flagged(self):
        check = validate_line(line(10, "kg", 1200, None), PRODUCTS["P001"], SETTINGS, None, None)
        self.assertEqual(codes(check), {IssueCode.CURRENCY_MISSING})

    def test_order_currency_is_used_when_the_price_has_no_mark(self):
        check = validate_line(line(10, "kg", 1200, None), PRODUCTS["P001"], SETTINGS, "KRW", None)
        self.assertTrue(check.ok)


class DeterminismAndOrderTest(unittest.TestCase):
    def test_same_input_gives_same_result(self):
        first = validate_line(line(10, "kg", 1500), PRODUCTS["P001"], SETTINGS, "KRW", None)
        second = validate_line(line(10, "kg", 1500), PRODUCTS["P001"], SETTINGS, "KRW", None)
        self.assertEqual(first, second)

    def test_normal_example_end_to_end(self):
        data = json.loads((ROOT / "extraction" / "example_normal.json").read_text(encoding="utf-8"))
        normalized = normalize_order(order_from_dict(data))
        products = [match_product(l.product_name, CATALOG.products).product for l in normalized.lines]
        checks = validate_lines(normalized, products, SETTINGS, None)
        onion, leek = checks
        self.assertTrue(onion.ok)
        self.assertEqual(onion.base_quantity, D("100"))
        self.assertEqual(codes(leek), {IssueCode.PRICE_MISSING})  # 대파: 단가가 원문에 없음
        self.assertEqual(leek.base_quantity, D("40"))  # 대파 1단 = 1kg

    def test_lines_and_products_must_pair_up(self):
        data = json.loads((ROOT / "extraction" / "example_normal.json").read_text(encoding="utf-8"))
        normalized = normalize_order(order_from_dict(data))
        with self.assertRaises(ValueError):
            validate_lines(normalized, [PRODUCTS["P001"]], SETTINGS, None)


if __name__ == "__main__":
    unittest.main()
