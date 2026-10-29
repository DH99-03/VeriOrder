import unittest
from datetime import date, datetime, timezone
from decimal import Decimal

from vibecoding_project.adapters.supabase_order_reader import SupabaseOrderReader
from vibecoding_project.adapters.supabase_rw import SupabaseRw
from vibecoding_project.domain.chat import AgreementKind

CUSTOMER, ONION, SCALLION = "c-1", "p-onion", "p-scallion"


def version(state="current", created="2026-10-29T02:26:00+00:00", mail="m-1", request="r-1", items=None):
    items = items if items is not None else [
        {"product_id": ONION, "quantity": 50, "unit": "kg", "unit_price": 1200},
        {"product_id": SCALLION, "quantity": 20, "unit": "단", "unit_price": 2800}]
    return {"state": state, "created_at": created, "from_request_id": request,
            "requests": None if mail is None else {"mail_message_id": mail}, "order_items": items}


def order(*versions, desired="2026-11-02", currency="KRW", order_id="o-1"):
    return {"id": order_id, "desired_date": desired, "currency": currency, "order_versions": list(versions)}


class Fake:
    def __init__(self, rows):
        self.rows, self.urls = rows, []

    def __call__(self, method, url, headers, data):
        self.urls.append((method, url, dict(headers)))
        return 200, self.rows


def reader(rows):
    fake = Fake(rows)
    return SupabaseOrderReader(SupabaseRw("https://x.supabase.co", "sb_publishable_T", user_jwt="USER.JWT", transport=fake)), fake


class OrderReaderTest(unittest.TestCase):
    def test_price_quantity_and_delivery_date_come_from_the_approved_order(self):
        found, fake = reader([order(version())])
        price = found.current(CUSTOMER, ONION, AgreementKind.UNIT_PRICE)
        self.assertEqual((price.value_number, price.unit, price.currency, price.origin, price.state), (Decimal("1200"), "kg", "KRW", "order", "current"))
        self.assertEqual((price.source_mail_id, price.request_id), ("m-1", "r-1"))
        self.assertEqual(price.recorded_at, datetime(2026, 10, 29, 2, 26, tzinfo=timezone.utc))
        quantity = found.current(CUSTOMER, SCALLION, AgreementKind.QUANTITY)
        self.assertEqual((quantity.value_number, quantity.unit), (Decimal("20"), "단"))
        self.assertEqual(found.current(CUSTOMER, ONION, AgreementKind.DELIVERY_DATE).value_date, date(2026, 11, 2))
        method, url, headers = fake.urls[0]
        self.assertIn(f"customer_id=eq.{CUSTOMER}", url)
        self.assertEqual(headers["Authorization"], "Bearer USER.JWT")  # 서버 키가 아니라 사용자 토큰

    def test_other_products_and_unsupported_kinds_are_not_found(self):
        found, _ = reader([order(version())])
        self.assertIsNone(found.current(CUSTOMER, "p-other", AgreementKind.UNIT_PRICE))
        self.assertIsNone(found.current(CUSTOMER, "p-other", AgreementKind.DELIVERY_DATE))
        self.assertIsNone(found.current(CUSTOMER, ONION, AgreementKind.OTHER))
        self.assertIsNone(found.current(CUSTOMER, None, AgreementKind.UNIT_PRICE))
        self.assertIsNone(reader([])[0].current(CUSTOMER, ONION, AgreementKind.UNIT_PRICE))

    def test_a_replaced_version_is_previous_and_the_current_version_wins(self):
        old = version("superseded", "2026-10-28T01:00:00+00:00", mail="m-0", request="r-0",
                      items=[{"product_id": ONION, "quantity": 40, "unit": "kg", "unit_price": 1100}])
        found, _ = reader([order(old, version())])
        self.assertEqual(found.current(CUSTOMER, ONION, AgreementKind.UNIT_PRICE).value_number, Decimal("1200"))
        previous = found.superseded(CUSTOMER, ONION, AgreementKind.UNIT_PRICE)
        self.assertEqual([(f.value_number, f.state, f.source_mail_id) for f in previous], [(Decimal("1100"), "superseded", "m-0")])

    def test_the_newest_of_several_orders_is_current_and_older_ones_are_previous(self):
        older = order(version(created="2026-10-27T01:00:00+00:00", mail="m-a", request="r-a",
                              items=[{"product_id": ONION, "quantity": 10, "unit": "kg", "unit_price": 1000}]), order_id="o-a")
        found, _ = reader([older, order(version())])
        self.assertEqual(found.current(CUSTOMER, ONION, AgreementKind.UNIT_PRICE).source_mail_id, "m-1")
        previous = found.superseded(CUSTOMER, ONION, AgreementKind.UNIT_PRICE)
        self.assertEqual([(f.source_mail_id, f.state) for f in previous], [("m-a", "superseded")])

    def test_a_line_without_a_price_or_a_version_without_a_mail_gives_no_fact(self):
        no_price = version(items=[{"product_id": ONION, "quantity": 5, "unit": "kg", "unit_price": None}])
        found, _ = reader([order(no_price, desired=None)])
        self.assertIsNone(found.current(CUSTOMER, ONION, AgreementKind.UNIT_PRICE))
        self.assertIsNone(found.current(CUSTOMER, ONION, AgreementKind.DELIVERY_DATE))
        self.assertEqual(found.current(CUSTOMER, ONION, AgreementKind.QUANTITY).value_number, Decimal("5"))
        self.assertIsNone(reader([order(version(mail=None))])[0].current(CUSTOMER, ONION, AgreementKind.UNIT_PRICE))


if __name__ == "__main__":
    unittest.main()
