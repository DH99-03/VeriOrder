import unittest
from decimal import Decimal

from vibecoding_project.adapters.supabase_price_card_source import SupabasePriceCardSource


class FakeRest:
    def __init__(self, rows):
        self.rows, self.calls = rows, []

    def select(self, table, **params):
        self.calls.append((table, params))
        return self.rows.get(table, [])


class FakeStore:
    def history(self, source, item_code):
        return [(source, item_code)]


VIEW_ROW = {"customer_id": "c", "customer_name": "가상 거래처", "product_id": "p", "product_name": "가상 양파", "base_unit": "kg",
            "order_no": "SO-000001", "ordered_at": "2026-10-28T01:00:00+00:00", "unit_price_krw": "24000",
            "quantity": "3", "base_quantity": "30"}


def source(view_rows=None, rows=None):
    view, rest = FakeRest({"price_card_view": view_rows or []}), FakeRest(rows or {})
    return SupabasePriceCardSource(view, rest, FakeStore()), view, rest


class AgreedTest(unittest.TestCase):
    def test_가장_최근_주문_한_줄을_읽어_숫자로_바꾼다(self):
        reader, view, _ = source([VIEW_ROW])
        agreed = reader.latest_agreed("c", "p")
        self.assertEqual((agreed.unit_price_krw, agreed.quantity, agreed.base_quantity), (Decimal(24000), Decimal(3), Decimal(30)))
        self.assertEqual(view.calls, [("price_card_view", {"customer_id": "eq.c", "product_id": "eq.p", "order": "ordered_at.desc", "limit": "1"})])

    def test_뷰에_수량_열이_아직_없으면_수량은_None이다(self):
        row = {k: v for k, v in VIEW_ROW.items() if k != "quantity"}
        self.assertIsNone(source([row])[0].latest_agreed("c", "p").quantity)

    def test_주문이_없으면_None(self):
        self.assertIsNone(source([])[0].latest_agreed("c", "p"))


class SettingsAndLinkTest(unittest.TestCase):
    def test_회사_설정의_빈_값은_None이다(self):
        settings = source(rows={"company_settings": [{"tolerance_pct": None, "baseline_days": None, "market_adapter": None}]})[0].settings()
        self.assertEqual((settings.tolerance_pct, settings.baseline_days, settings.market_adapter), (None, None, None))

    def test_회사_설정을_숫자로_바꾼다(self):
        settings = source(rows={"company_settings": [{"tolerance_pct": "10", "baseline_days": 3, "market_adapter": "kamis"}]})[0].settings()
        self.assertEqual((settings.tolerance_pct, settings.baseline_days, settings.market_adapter), (Decimal(10), 3, "kamis"))

    def test_시세_연결은_어댑터가_정해졌으면_그_출처만_고른다(self):
        reader, _, rest = source(rows={"product_market_map": [{"source": "kamis", "item_code": "x", "market_unit": "kg", "factor_to_base": "1"}]})
        link = reader.market_link("p", "kamis")
        self.assertEqual((link.source, link.factor_to_base), ("kamis", Decimal(1)))
        self.assertEqual(rest.calls[0][1]["source"], "eq.kamis")
        reader.market_link("p", None)
        self.assertNotIn("source", rest.calls[1][1])

    def test_연결이_없으면_None(self):
        self.assertIsNone(source()[0].market_link("p", None))


if __name__ == "__main__":
    unittest.main()
