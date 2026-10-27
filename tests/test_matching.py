import unittest
from decimal import Decimal
from pathlib import Path

from vibecoding_project.adapters.catalog_json import load_catalog
from vibecoding_project.domain.catalog import Customer, Product
from vibecoding_project.domain.matching import (
    confirm_alias,
    identify_customer,
    match_product,
)

CATALOG_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "catalog"
CATALOG = load_catalog(CATALOG_DIR / "products.json", CATALOG_DIR / "customers.json")


def product(pid: str, name: str, aliases=()) -> Product:
    return Product(pid, name, tuple(aliases), "kg", {"kg": Decimal("1")}, Decimal("1000"))


class IdentifyCustomerTest(unittest.TestCase):
    def test_exact_sender_address_identifies_the_customer(self):
        match = identify_customer("order@gasang-sikdang.example", CATALOG.customers)
        self.assertEqual(match.status, "matched")
        self.assertEqual(match.customer.id, "C001")

    def test_case_and_surrounding_spaces_are_ignored(self):
        match = identify_customer("  ORDER@Gasang-Sikdang.example ", CATALOG.customers)
        self.assertEqual(match.customer.id, "C001")

    def test_similar_address_is_never_matched(self):
        for address in ("order@gasang-sikdang.com", "order@gasang-sikdang.example.evil",
                        "orders@gasang-sikdang.example", "gasang@sample.example", ""):
            with self.subTest(address):
                match = identify_customer(address, CATALOG.customers)
                self.assertEqual((match.status, match.customer), ("none", None))

    def test_same_address_on_two_customers_is_ambiguous(self):
        customers = (
            Customer("C1", "가", (), ("same@sample.example",), "KRW"),
            Customer("C2", "나", (), ("same@sample.example",), "KRW"),
        )
        match = identify_customer("same@sample.example", customers)
        self.assertEqual(match.status, "ambiguous")
        self.assertIsNone(match.customer)
        self.assertEqual({c.id for c in match.candidates}, {"C1", "C2"})


class MatchProductTest(unittest.TestCase):
    def test_exact_alias_name_and_id_match(self):
        for text, pid in (("양파", "P001"), ("국산양파", "P001"), ("P001", "P001"), ("파", "P002"), ("고추", "P006")):
            with self.subTest(text):
                result = match_product(text, CATALOG.products)
                self.assertEqual((result.status, result.product.id), ("matched", pid))

    def test_spaces_and_case_are_ignored_but_nothing_else(self):
        self.assertEqual(match_product("  양파  ", CATALOG.products).product.id, "P001")
        self.assertEqual(match_product("p001", CATALOG.products).product.id, "P001")

    def test_no_partial_or_similar_match(self):
        for text in ("양", "양파즙", "Garlic (peeled)", "", "   "):
            with self.subTest(text):
                result = match_product(text, CATALOG.products)
                self.assertEqual((result.status, result.product, result.candidates), ("none", None, ()))

    def test_same_alias_on_two_products_is_ambiguous(self):
        products = (product("A", "사과", ["과일"]), product("B", "배", ["과일"]))
        result = match_product("과일", products)
        self.assertEqual(result.status, "ambiguous")
        self.assertIsNone(result.product)
        self.assertEqual({p.id for p in result.candidates}, {"A", "B"})

    def test_confirmed_alias_is_used_next_time(self):
        learned = confirm_alias("햇 양파 특", "P001", {})
        result = match_product("햇  양파 특", CATALOG.products, learned)
        self.assertEqual((result.status, result.product.id), ("matched", "P001"))

    def test_confirm_alias_does_not_change_the_given_mapping(self):
        original: dict[str, str] = {}
        confirm_alias("새 이름", "P001", original)
        self.assertEqual(original, {})

    def test_learned_alias_pointing_to_unknown_product_is_ignored(self):
        learned = confirm_alias("유령", "P999", {})
        self.assertEqual(match_product("유령", CATALOG.products, learned).status, "none")

    def test_learned_alias_that_collides_with_another_product_is_ambiguous(self):
        learned = confirm_alias("마늘", "P001", {})  # P005 깐마늘의 별칭과 겹침
        result = match_product("마늘", CATALOG.products, learned)
        self.assertEqual(result.status, "ambiguous")
        self.assertEqual({p.id for p in result.candidates}, {"P001", "P005"})


if __name__ == "__main__":
    unittest.main()
