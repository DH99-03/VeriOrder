import json
import unittest
from datetime import date, datetime, timezone
from decimal import Decimal

from vibecoding_project.adapters.supabase_order_repository import SupabaseOrderRepository, next_order_number
from vibecoding_project.adapters.supabase_rest import SupabaseError
from vibecoding_project.adapters.supabase_rw import SupabaseRw
from vibecoding_project.domain.order_repository import DuplicateOrderError
from vibecoding_project.domain.orders import (
    Order, OrderHeader, OrderItem, OrderValidationError, OrderVersion, VersionState, register_order)
from vibecoding_project.domain.request_flow import ConcurrentChangeError

D = Decimal
T1 = datetime(2026, 5, 11, 10, 0, tzinfo=timezone.utc)
OID, RID, CID, PID = ("00000000-0000-4000-8000-00000000000%d" % n for n in (1, 2, 3, 4))
HEADER = OrderHeader("PO-1", "서울 본점", date(2026, 5, 14), "KRW")
ITEMS = (OrderItem(PID, D("100"), "kg", D("100"), D("1200"), checks={"price_missing": "단가 없음"}),
         OrderItem(PID, D("3"), "박스", D("60"), None))


def db_row():
    items = [{"line_no": 2, "product_id": PID, "quantity": "3", "unit": "박스", "base_quantity": "60", "unit_price": None,
              "unit_price_krw": None, "fx_rate": None, "fx_as_of": None, "checks": {}},
             {"line_no": 1, "product_id": PID, "quantity": "100", "unit": "kg", "base_quantity": "100", "unit_price": "1200",
              "unit_price_krw": None, "fx_rate": None, "fx_as_of": None, "checks": {"price_missing": "단가 없음"}}]
    return {"id": OID, "order_no": "SO-000001", "idempotency_key": "k1", "request_id": RID, "customer_id": CID,
            "order_versions": [{
                "version": 1, "state": "current", "from_request_id": RID, "created_at": "2026-05-11T10:00:00+00:00",
                "header": {"po_number": "PO-1", "ship_to": "서울 본점", "desired_date": "2026-05-14", "currency": "KRW"},
                "order_items": items}]}


class Fake:
    def __init__(self, status=200, body=None):
        self.status, self.body, self.calls = status, body, []

    def __call__(self, method, url, headers, data):
        self.calls.append((method, url, data and json.loads(data)))
        return self.status, self.body


def repo(status=200, body=None):
    fake = Fake(status, body)
    return SupabaseOrderRepository(SupabaseRw("https://x.supabase.co", "sb_secret_T", transport=fake)), fake


def order(version=1) -> Order:
    return Order(OID, "SO-000001", "k1", RID, CID, (OrderVersion(version, VersionState.CURRENT, ITEMS, HEADER, RID, T1),))


class ReadTest(unittest.TestCase):
    def test_row_becomes_the_domain_order_with_items_in_line_order(self):
        found, fake = repo(body=[db_row()])
        self.assertEqual(found.find_by_idempotency_key("k1"), order())
        self.assertIn("idempotency_key=eq.k1", fake.calls[0][1])

    def test_no_row_means_none_and_get_raises_key_error(self):
        empty, _ = repo(body=[])
        self.assertIsNone(empty.find_by_request(RID))
        with self.assertRaises(KeyError):
            empty.get(OID)


class AddTest(unittest.TestCase):
    def test_payload_uses_strings_for_numbers_and_zones_for_times(self):
        saver, fake = repo(body=db_row())
        saver.add(order())
        _, url, payload = fake.calls[0]
        self.assertTrue(url.endswith("/rpc/add_order"))
        version = payload["p_order"]["version"]
        self.assertEqual(payload["p_order"]["order_id"], OID)
        self.assertEqual(version["created_at"], "2026-05-11T10:00:00+00:00")
        self.assertEqual(version["header"]["desired_date"], "2026-05-14")
        first, second = version["items"]
        self.assertEqual((first["quantity"], first["unit_price"], second["unit_price"]), ("100", "1200", None))
        self.assertEqual(first["checks"], {"price_missing": "단가 없음"})

    def test_naive_time_is_refused_before_sending(self):
        naive = OrderVersion(1, VersionState.CURRENT, ITEMS, HEADER, RID, datetime(2026, 5, 11))
        saver, fake = repo()
        with self.assertRaises(ValueError):
            saver.add(Order(OID, "SO-1", "k1", RID, CID, (naive,)))
        self.assertEqual(fake.calls, [])

    def test_db_reasons_map_to_domain_errors(self):
        for reason, error in (("duplicate_order", DuplicateOrderError), ("invalid_input", OrderValidationError),
                              ("invalid_reference", OrderValidationError)):
            with self.subTest(reason):
                saver, _ = repo(400, {"code": "x", "message": f"{reason}: 설명"})
                with self.assertRaises(error):
                    saver.add(order())

    def test_other_db_errors_are_not_swallowed(self):
        saver, _ = repo(401, {"code": "42501", "message": "forbidden: 서버만"})
        with self.assertRaises(SupabaseError):
            saver.add(order())


class AmendTest(unittest.TestCase):
    def test_amendment_sends_the_version_the_caller_read_and_the_next_version(self):
        saver, fake = repo(body=db_row())
        after = Order(OID, "SO-000001", "k1", RID, CID, (
            OrderVersion(1, VersionState.SUPERSEDED, ITEMS, HEADER, RID, T1),
            OrderVersion(2, VersionState.CURRENT, ITEMS[:1], HEADER, RID, T1)))
        saver.save_amendment(order(), after)
        payload = fake.calls[0][2]
        self.assertEqual((payload["p_order_id"], payload["p_expected_version"], payload["p_version"]["version"]), (OID, 1, 2))
        self.assertEqual(len(payload["p_version"]["items"]), 1)

    def test_concurrent_change_maps_to_the_domain_error(self):
        saver, _ = repo(400, {"code": "P0001", "message": "concurrent_change: 바뀜"})
        with self.assertRaises(ConcurrentChangeError):
            saver.save_amendment(order(), order(2))


class OrderNumberTest(unittest.TestCase):
    def test_number_comes_from_the_db_function(self):
        fake = Fake(body="SO-000007")
        self.assertEqual(next_order_number(SupabaseRw("https://x.supabase.co", "sb_secret_T", transport=fake))(), "SO-000007")
        self.assertTrue(fake.calls[0][1].endswith("/rpc/next_order_no"))


class DomainFlowTest(unittest.TestCase):
    def test_register_works_through_the_domain_function(self):
        saver, _ = repo()
        saver._rest._send = lambda method, url, headers, data: (200, [] if method == "GET" else db_row())
        result = register_order(saver, request_id=RID, customer_id=CID, header=HEADER, items=ITEMS, idempotency_key="k1",
                                at=T1, new_order_id=lambda: OID, new_order_number=lambda: "SO-000001")
        self.assertTrue(result.created)


if __name__ == "__main__":
    unittest.main()
