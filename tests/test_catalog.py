import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from vibecoding_project.adapters.catalog_json import CatalogFormatError, load_catalog

CATALOG_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "catalog"
PRODUCTS = CATALOG_DIR / "products.json"
CUSTOMERS = CATALOG_DIR / "customers.json"


class LoadFixtureCatalogTest(unittest.TestCase):
    def test_loads_twenty_products_and_three_customers(self):
        catalog = load_catalog(PRODUCTS, CUSTOMERS)
        self.assertEqual(len(catalog.products), 20)
        self.assertEqual(len(catalog.customers), 3)

    def test_product_fields_are_exact_decimals(self):
        by_id = {p.id: p for p in load_catalog(PRODUCTS, CUSTOMERS).products}
        onion = by_id["P001"]
        self.assertEqual(onion.name, "양파")
        self.assertEqual(onion.aliases, ("양파", "국산양파", "햇양파"))
        self.assertEqual(onion.base_unit, "kg")
        self.assertEqual(onion.units, {"kg": Decimal("1"), "망": Decimal("15"), "박스": Decimal("20")})
        self.assertEqual(onion.contract_price, Decimal("1200"))
        self.assertEqual(by_id["P007"].units["포기"], Decimal("2.5"))

    def test_customer_fields(self):
        by_id = {c.id: c for c in load_catalog(PRODUCTS, CUSTOMERS).customers}
        self.assertEqual(by_id["C001"].sender_addresses, ("order@gasang-sikdang.example",))
        self.assertEqual(by_id["C003"].currency, "USD")


class InvalidCatalogTest(unittest.TestCase):
    def write(self, directory: str, name: str, data) -> Path:
        path = Path(directory) / name
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return path

    def product(self, **changes) -> dict:
        base = {"id": "P1", "name": "양파", "aliases": ["양파"], "base_unit": "kg",
                "units": {"kg": 1}, "contract_price": 1200}
        return {**base, **changes}

    def load(self, products, customers=None):
        with tempfile.TemporaryDirectory() as directory:
            products_path = self.write(directory, "products.json", {"products": products})
            customers_path = self.write(directory, "customers.json", {"customers": customers or []})
            return load_catalog(products_path, customers_path)

    def test_valid_minimal_catalog_loads(self):
        self.assertEqual(len(self.load([self.product()]).products), 1)

    def test_missing_key_names_the_product_and_key(self):
        broken = self.product()
        del broken["contract_price"]
        with self.assertRaises(CatalogFormatError) as raised:
            self.load([broken])
        self.assertIn("P1", str(raised.exception))
        self.assertIn("contract_price", str(raised.exception))
        self.assertIn("확인", str(raised.exception))

    def test_non_positive_price_or_factor_is_rejected(self):
        for changes in ({"contract_price": 0}, {"contract_price": -5}, {"units": {"kg": 0}}, {"units": {"kg": -1}}):
            with self.subTest(changes):
                with self.assertRaises(CatalogFormatError):
                    self.load([self.product(**changes)])

    def test_base_unit_must_be_a_known_unit_with_factor_one(self):
        for units in ({"박스": 20}, {"kg": 2}):
            with self.subTest(units):
                with self.assertRaises(CatalogFormatError):
                    self.load([self.product(units=units)])

    def test_duplicate_product_id_is_rejected(self):
        with self.assertRaises(CatalogFormatError):
            self.load([self.product(), self.product(name="대파")])

    def test_unreadable_file_names_the_path(self):
        with self.assertRaises(CatalogFormatError) as raised:
            load_catalog(Path("no-such-dir") / "products.json", CUSTOMERS)
        self.assertIn("products.json", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
