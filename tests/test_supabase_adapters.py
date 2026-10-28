import json
import unittest
from datetime import date, datetime, timezone
from decimal import Decimal

from vibecoding_project.adapters.supabase_market_store import SupabaseMarketStore
from vibecoding_project.adapters.supabase_rest import SupabaseError, SupabaseRest
from vibecoding_project.domain.market import MarketReading, ReadStatus

URL = "https://example.supabase.co"
NEW_KEY = "sb_secret_TESTKEY"
LEGACY_KEY = "eyJTESTJWT"


class FakeTransport:
    def __init__(self, status=200, body=None):
        self.status, self.body, self.calls = status, body, []

    def __call__(self, method, url, headers, data):
        self.calls.append((method, url, dict(headers), data))
        return self.status, self.body


class Headers(unittest.TestCase):
    def headers(self, key, **options):
        transport = FakeTransport(body=[])
        SupabaseRest(URL, key, transport=transport, **options).select("products")
        return transport.calls[0][2]

    def test_new_format_key_is_sent_only_as_apikey(self):
        headers = self.headers(NEW_KEY)
        self.assertEqual(headers["apikey"], NEW_KEY)
        self.assertNotIn("Authorization", headers)

    def test_legacy_jwt_key_is_also_sent_as_authorization(self):
        self.assertEqual(self.headers(LEGACY_KEY)["Authorization"], f"Bearer {LEGACY_KEY}")

    def test_user_token_is_forwarded_so_the_db_judges_by_that_users_role(self):
        headers = self.headers("sb_publishable_X", user_jwt="USER.JWT")
        self.assertEqual((headers["apikey"], headers["Authorization"]), ("sb_publishable_X", "Bearer USER.JWT"))


class Calls(unittest.TestCase):
    def test_select_builds_the_query_and_returns_rows(self):
        transport = FakeTransport(body=[{"a": 1}])
        rows = SupabaseRest(URL, NEW_KEY, transport=transport).select("product_market_map", source="eq.kamis", order="item_code.asc")
        self.assertEqual(rows, [{"a": 1}])
        self.assertEqual(transport.calls[0][:2], ("GET", f"{URL}/rest/v1/product_market_map?source=eq.kamis&order=item_code.asc"))

    def test_rpc_posts_json_arguments_in_korean_safely(self):
        transport = FakeTransport(body={"ok": True})
        SupabaseRest(URL, NEW_KEY, transport=transport).rpc("f", {"p_reason": "못 읽음"})
        method, url, _, data = transport.calls[0]
        self.assertEqual((method, url), ("POST", f"{URL}/rest/v1/rpc/f"))
        self.assertEqual(json.loads(data), {"p_reason": "못 읽음"})

    def test_db_refusal_becomes_an_error_with_a_reason_and_no_key(self):
        transport = FakeTransport(401, {"code": "42501", "message": "forbidden: 시세는 서버만 저장할 수 있습니다."})
        with self.assertRaises(SupabaseError) as caught:
            SupabaseRest(URL, NEW_KEY, transport=transport).rpc("f", {})
        error = caught.exception
        self.assertEqual((error.http_status, error.code, error.reason), (401, "42501", "forbidden"))
        self.assertNotIn(NEW_KEY, str(error))

    def test_refusal_without_a_body_still_raises(self):
        with self.assertRaises(SupabaseError):
            SupabaseRest(URL, NEW_KEY, transport=FakeTransport(500, None)).select("t")


ROW = {"source": "kamis", "item_code": "245:00:04", "as_of": "2026-10-27", "status": "read", "value": 1253,
       "unit": "원/kg", "raw": {"market": "가락도매"}, "fetched_at": "2026-10-28T01:00:00+00:00"}


class MarketStore(unittest.TestCase):
    def reading(self, status=ReadStatus.READ, value=Decimal("1253.5")):
        return MarketReading("kamis", "245:00:04", date(2026, 10, 27), status, value, "원/kg", {"market": "가락도매"})

    def test_save_calls_the_db_function_with_plain_values_and_parses_the_answer(self):
        transport = FakeTransport(body=ROW)
        stored = SupabaseMarketStore(SupabaseRest(URL, NEW_KEY, transport=transport)).save(self.reading())
        args = json.loads(transport.calls[0][3])
        self.assertEqual(transport.calls[0][1], f"{URL}/rest/v1/rpc/upsert_market_reading")
        self.assertEqual((args["p_status"], args["p_value"], args["p_as_of"]), ("read", "1253.5", "2026-10-27"))
        self.assertEqual((stored.reading.value, stored.fetched_at), (Decimal("1253"), datetime(2026, 10, 28, 1, tzinfo=timezone.utc)))

    def test_empty_reading_sends_no_value(self):
        transport = FakeTransport(body={**ROW, "status": "empty", "value": None})
        stored = SupabaseMarketStore(SupabaseRest(URL, NEW_KEY, transport=transport)).save(self.reading(ReadStatus.EMPTY, None))
        self.assertIsNone(json.loads(transport.calls[0][3])["p_value"])
        self.assertEqual((stored.reading.status, stored.reading.value), (ReadStatus.EMPTY, None))

    def test_history_asks_for_one_item_oldest_first(self):
        transport = FakeTransport(body=[ROW])
        rows = SupabaseMarketStore(SupabaseRest(URL, NEW_KEY, transport=transport)).history("kamis", "245:00:04")
        self.assertEqual(len(rows), 1)
        self.assertIn("source=eq.kamis", transport.calls[0][1])
        self.assertIn("order=as_of.asc", transport.calls[0][1])


if __name__ == "__main__":
    unittest.main()
