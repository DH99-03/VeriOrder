import unittest
from decimal import Decimal
from pathlib import Path

from vibecoding_project.adapters.catalog_json import load_catalog
from vibecoding_project.domain.catalog import CompanySettings
from vibecoding_project.domain.normalize import NormalizedLine, NormalizedOrder
from vibecoding_project.domain.question_draft import build_question_draft
from vibecoding_project.domain.validation import validate_line

D = Decimal
ROOT = Path(__file__).resolve().parents[1] / "fixtures" / "catalog"
CATALOG = load_catalog(ROOT / "products.json", ROOT / "customers.json")
PRODUCTS = {p.id: p for p in CATALOG.products}
SETTINGS = CompanySettings(tolerance_pct=D("10"))


def nline(name="x", qty="10", unit="kg", price="1200", currency="KRW") -> NormalizedLine:
    return NormalizedLine(name, None if qty is None else D(qty), unit,
                          None if price is None else D(price), currency if price is not None else None, ())


def draft(lines, product_ids, *, customer="가상식당", subject="주문 드립니다", order_currency="KRW"):
    products = [PRODUCTS.get(pid) for pid in product_ids]
    order = NormalizedOrder("PO-1", None, None, order_currency, tuple(lines), ())
    checks = [validate_line(line, product, SETTINGS, order_currency, None) for line, product in zip(lines, products)]
    return build_question_draft(sender_address="buyer@sample.example", original_subject=subject,
                                customer_name=customer, order=order, checks=checks, products=products)


class QuestionDraftTest(unittest.TestCase):
    def test_exact_wording_for_a_missing_unit_and_a_missing_quantity(self):
        result = draft([nline("양파", "10", None, None), nline("대파", None, "kg", None)], ["P001", "P002"])
        self.assertEqual(result.to_address, "buyer@sample.example")
        self.assertEqual(result.subject, "Re: 주문 드립니다")
        self.assertEqual(
            result.body,
            "안녕하세요, 가상식당님.\n"
            "보내 주신 주문 메일을 확인하던 중 아래 내용을 알 수 없어 문의드립니다.\n"
            "\n"
            "1. 양파: 단위를 알려 주세요. (예: kg, 망, 박스)\n"
            "2. 대파: 수량을 알려 주세요.\n"
            "\n"
            "확인해 주시면 바로 처리하겠습니다.\n"
            "감사합니다.",
        )

    def test_unknown_unit_is_named_back_to_the_customer(self):
        result = draft([nline("양파", "5", "포대", "1200")], ["P001"])
        self.assertIn("1. 양파: '포대'은(는) 등록된 단위가 아닙니다. 단위를 다시 알려 주세요.", result.body)

    def test_quantity_not_positive(self):
        result = draft([nline("양파", "0", "kg", "1200")], ["P001"])
        self.assertIn("1. 양파: 수량이 0 이하로 읽혀 다시 확인 부탁드립니다.", result.body)

    def test_price_with_unknown_currency_asks_for_the_currency(self):
        result = draft([nline("양파", "10", "kg", "1200", currency=None)], ["P001"], order_currency=None)
        self.assertIn("1. 양파: 단가의 통화(원, USD 등)를 알려 주세요.", result.body)

    def test_several_problems_on_one_line_share_one_item(self):
        result = draft([nline("양파", None, None, None)], ["P001"])
        self.assertEqual([item.line_number for item in result.items], [1])
        self.assertIn("1. 양파: 수량을 알려 주세요. 단위를 알려 주세요. (예: kg, 망, 박스)", result.body)

    def test_nothing_to_ask_gives_no_draft(self):
        self.assertIsNone(draft([nline("양파", "10", "kg", "1200")], ["P001"]))

    def test_things_that_are_not_missing_required_values_are_not_asked(self):
        lines = [nline("양파", "10", "kg", None),         # 단가 누락
                 nline("양파", "10", "kg", "99999"),       # 허용 오차 밖
                 nline("Garlic", "10", "kg", "1200")]     # 상품 미매칭
        self.assertIsNone(draft(lines, ["P001", "P001", None]))

    def test_unmatched_product_is_labelled_with_the_original_name_or_line_number(self):
        named = draft([nline("Garlic", None, "kg", None)], [None])
        self.assertIn("1. Garlic: 수량을 알려 주세요.", named.body)
        unnamed = draft([nline(None, None, "kg", None)], [None])
        self.assertIn("1. 1번째 줄: 수량을 알려 주세요.", unnamed.body)

    def test_unknown_customer_name_falls_back(self):
        result = draft([nline("양파", None, "kg", None)], ["P001"], customer=None)
        self.assertTrue(result.body.startswith("안녕하세요, 담당자님."))

    def test_subject_is_not_prefixed_twice(self):
        result = draft([nline("양파", None, "kg", None)], ["P001"], subject="Re: 주문 드립니다")
        self.assertEqual(result.subject, "Re: 주문 드립니다")

    def test_same_input_gives_same_draft(self):
        args = ([nline("양파", None, "kg", None)], ["P001"])
        self.assertEqual(draft(*args), draft(*args))


if __name__ == "__main__":
    unittest.main()
