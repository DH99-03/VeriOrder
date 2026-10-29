import unittest
from decimal import Decimal

from vibecoding_project.adapters.catalog_json import CatalogFormatError
from vibecoding_project.adapters.supabase_catalog import load_catalog_from_db, load_settings_from_db
from vibecoding_project.adapters.supabase_rest import SupabaseRest

PRODUCTS = [{"id": "p1", "name": "양파", "category": "채소", "base_unit": "kg", "contract_price": "1200",
             "product_aliases": [{"alias": "깐양파"}],
             "product_units": [{"unit": "kg", "factor": "1"}, {"unit": "박스", "factor": "20"}]}]
CUSTOMERS = [{"id": "c1", "name": "가나다식당", "currency": "KRW", "delivery_address": None, "order_format": "body",
              "customer_senders": [{"address": "a@example.com"}]}]


class Routes:
    def __init__(self, tables):
        self.tables, self.urls = tables, []

    def __call__(self, method, url, headers, data):
        self.urls.append(url)
        table = url.split("/rest/v1/")[1].split("?")[0]
        return 200, self.tables[table]


def rest(tables):
    routes = Routes(tables)
    return SupabaseRest("https://x.supabase.co", "sb_secret_T", transport=routes), routes


class CatalogTest(unittest.TestCase):
    def test_rows_become_the_same_catalog_the_json_loader_makes(self):
        client, routes = rest({"products": PRODUCTS, "customers": CUSTOMERS})
        catalog = load_catalog_from_db(client)
        product, customer = catalog.products[0], catalog.customers[0]
        self.assertEqual((product.id, product.aliases, product.base_unit, product.contract_price),
                         ("p1", ("깐양파",), "kg", Decimal("1200")))
        self.assertEqual(product.units, {"kg": Decimal("1"), "박스": Decimal("20")})
        self.assertEqual((customer.sender_addresses, customer.aliases, customer.delivery_address),
                         (("a@example.com",), (), ""))
        self.assertTrue(all("select=" in url for url in routes.urls))

    def test_product_without_contract_price_is_loaded_with_none_not_guessed(self):
        # 2026-10-29 운영: 상품 98개를 기준 단가 없이 넣자 상품 목록 읽기가 통째로 실패해 추출이 멈췄다. 비어 있으면 None으로 읽는다
        client, _ = rest({"products": [{**PRODUCTS[0], "contract_price": None}], "customers": CUSTOMERS})
        self.assertIsNone(load_catalog_from_db(client).products[0].contract_price)

    def test_zero_or_negative_contract_price_is_still_reported(self):
        for bad_price in ("0", "-5"):
            client, _ = rest({"products": [{**PRODUCTS[0], "contract_price": bad_price}], "customers": CUSTOMERS})
            with self.assertRaises(CatalogFormatError) as caught:
                load_catalog_from_db(client)
            self.assertIn("contract_price", str(caught.exception))

    def test_base_unit_missing_from_units_is_reported(self):
        bad = [{**PRODUCTS[0], "product_units": [{"unit": "박스", "factor": "20"}]}]
        client, _ = rest({"products": bad, "customers": CUSTOMERS})
        with self.assertRaises(CatalogFormatError):
            load_catalog_from_db(client)


class SettingsTest(unittest.TestCase):
    def test_tolerance_is_read_as_decimal(self):
        client, _ = rest({"company_settings": [{"id": 1, "tolerance_pct": "10", "baseline_days": 3}]})
        self.assertEqual(load_settings_from_db(client).tolerance_pct, Decimal("10"))

    def test_unset_tolerance_stays_none(self):
        client, _ = rest({"company_settings": [{"id": 1, "tolerance_pct": None, "baseline_days": None}]})
        self.assertIsNone(load_settings_from_db(client).tolerance_pct)

    def test_missing_settings_row_is_an_error_with_a_hint(self):
        client, _ = rest({"company_settings": []})
        with self.assertRaises(CatalogFormatError) as caught:
            load_settings_from_db(client)
        self.assertIn("해결", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
