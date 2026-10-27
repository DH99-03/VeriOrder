import unittest
from decimal import Decimal

from vibecoding_project.domain.comparable import (
    Change,
    ComparableLine,
    ComparableOrder,
    diff_orders,
)

D = Decimal


def line(key="P001", qty="2", unit="박스", price="1200", label=None) -> ComparableLine:
    return ComparableLine(key, label or key, None if qty is None else D(qty), unit,
                          None if price is None else D(price))


def order(lines=(), **header) -> ComparableOrder:
    base = {"po_number": "PO-1", "ship_to": "서울 본점", "desired_date": "2026-05-14", "currency": "KRW"}
    return ComparableOrder({**base, **header}, tuple(lines))


class DiffOrdersTest(unittest.TestCase):
    def test_identical_orders_have_no_changes(self):
        self.assertEqual(diff_orders(order([line()]), order([line()])), ())

    def test_changed_quantity_is_reported_with_before_and_after(self):
        changes = diff_orders(order([line(qty="2")]), order([line(qty="3")]))
        self.assertEqual(changes, (Change("line", "changed", "P001", "P001", "quantity", "2", "3"),))

    def test_numeric_equality_ignores_trailing_zeros(self):
        self.assertEqual(diff_orders(order([line(qty="100")]), order([line(qty="100.0")])), ())

    def test_changed_unit_and_price(self):
        changes = diff_orders(order([line()]), order([line(unit="kg", price="1300")]))
        self.assertEqual({(c.field, c.before, c.after) for c in changes},
                         {("unit", "박스", "kg"), ("unit_price", "1200", "1300")})

    def test_fields_the_new_mail_does_not_mention_are_not_changes(self):
        new = order([line(qty="3", unit=None, price=None)], ship_to=None, desired_date=None, currency=None)
        self.assertEqual({c.field for c in diff_orders(order([line()]), new)}, {"quantity"})

    def test_lines_not_mentioned_in_the_new_mail_are_kept(self):
        old = order([line("P001"), line("P002", qty="1")])
        self.assertEqual(diff_orders(old, order([line("P001")])), ())

    def test_new_line_is_reported_as_added(self):
        changes = diff_orders(order([line("P001")]), order([line("P001"), line("P003", qty="5", unit="kg", label="감자")]))
        self.assertEqual(changes, (Change("line", "added", "P003", "감자", None, None, "5 kg"),))

    def test_header_change(self):
        changes = diff_orders(order(), order(ship_to="부산 지점", desired_date="2026-05-20"))
        self.assertEqual({(c.field, c.before, c.after) for c in changes},
                         {("ship_to", "서울 본점", "부산 지점"), ("desired_date", "2026-05-14", "2026-05-20")})
        self.assertTrue(all(c.scope == "header" for c in changes))

    def test_same_product_listed_twice_matches_by_occurrence(self):
        old = order([line("P001", qty="1"), line("P001", qty="2")])
        new = order([line("P001", qty="1"), line("P001", qty="5")])
        changes = diff_orders(old, new)
        self.assertEqual([(c.field, c.before, c.after) for c in changes], [("quantity", "2", "5")])

    def test_unmatched_products_compare_by_name_key(self):
        old = order([line("name:garlic", label="Garlic")])
        self.assertEqual(diff_orders(old, order([line("name:garlic", label="Garlic")])), ())

    def test_same_input_gives_same_result(self):
        old, new = order([line()]), order([line(qty="9")])
        self.assertEqual(diff_orders(old, new), diff_orders(old, new))


if __name__ == "__main__":
    unittest.main()
