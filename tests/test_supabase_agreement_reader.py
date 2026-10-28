import unittest
from datetime import date
from decimal import Decimal

from vibecoding_project.adapters.supabase_agreement_reader import SupabaseAgreementReader
from vibecoding_project.adapters.supabase_rw import SupabaseRw
from vibecoding_project.domain.chat import AgreementKind

CUSTOMER, PRODUCT = "00000000-0000-4000-8000-000000000001", "00000000-0000-4000-8000-000000000002"


def row(**changes):
    base = {"id": "a-1", "customer_id": CUSTOMER, "product_id": PRODUCT, "kind": "unit_price", "value_number": 1400,
            "value_date": None, "unit": "kg", "currency": "KRW", "summary": "11월부터 인상", "state": "current",
            "source_mail_id": "m-1", "request_id": "r-1", "effective_from": "2026-11-01"}
    return {**base, **changes}


class Fake:
    def __init__(self, rows):
        self.rows, self.urls = rows, []

    def __call__(self, method, url, headers, data):
        self.urls.append((method, url, dict(headers)))
        return 200, self.rows


def reader(rows):
    fake = Fake(rows)
    client = SupabaseRw("https://x.supabase.co", "sb_publishable_T", user_jwt="USER.JWT", transport=fake)
    return SupabaseAgreementReader(client), fake


class ReaderTest(unittest.TestCase):
    def test_current_reads_one_current_row_with_the_users_token_and_maps_it(self):
        found, fake = reader([row()])
        fact = found.current(CUSTOMER, PRODUCT, AgreementKind.UNIT_PRICE)
        self.assertEqual((fact.agreement_id, fact.kind, fact.value_number, fact.unit, fact.currency, fact.state),
                         ("a-1", AgreementKind.UNIT_PRICE, Decimal("1400"), "kg", "KRW", "current"))
        self.assertEqual((fact.source_mail_id, fact.request_id, fact.effective_from), ("m-1", "r-1", date(2026, 11, 1)))
        method, url, headers = fake.urls[0]
        for part in (f"customer_id=eq.{CUSTOMER}", f"product_id=eq.{PRODUCT}", "kind=eq.unit_price", "state=eq.current", "limit=1"):
            self.assertIn(part, url)
        self.assertEqual(headers["Authorization"], "Bearer USER.JWT")  # 서버 키가 아니라 사용자 토큰

    def test_no_row_means_none(self):
        found, _ = reader([])
        self.assertIsNone(found.current(CUSTOMER, PRODUCT, AgreementKind.UNIT_PRICE))

    def test_a_missing_product_is_filtered_as_null_not_as_any_product(self):
        found, fake = reader([row(product_id=None, kind="delivery_date", value_number=None, value_date="2026-11-30")])
        fact = found.current(CUSTOMER, None, AgreementKind.DELIVERY_DATE)
        self.assertEqual((fact.product_id, fact.value_date, fact.value_number), (None, date(2026, 11, 30), None))
        self.assertIn("product_id=is.null", fake.urls[0][1])

    def test_superseded_reads_old_rows_newest_first(self):
        found, fake = reader([row(id="a-2", value_number=1300, state="superseded"), row(id="a-3", value_number=1200, state="superseded")])
        facts = found.superseded(CUSTOMER, PRODUCT, AgreementKind.UNIT_PRICE)
        self.assertEqual([f.value_number for f in facts], [Decimal("1300"), Decimal("1200")])
        self.assertIn("state=eq.superseded", fake.urls[0][1])
        self.assertIn("order=created_at.desc", fake.urls[0][1])

    def test_decimal_values_keep_their_digits(self):
        found, _ = reader([row(value_number="5.4", currency="USD")])
        self.assertEqual(found.current(CUSTOMER, PRODUCT, AgreementKind.UNIT_PRICE).value_number, Decimal("5.4"))


if __name__ == "__main__":
    unittest.main()
