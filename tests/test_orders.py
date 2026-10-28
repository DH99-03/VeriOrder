import unittest
from dataclasses import replace
from datetime import date, datetime, timezone
from decimal import Decimal
from itertools import count

from vibecoding_project.adapters.memory_order_repository import MemoryOrderRepository
from vibecoding_project.domain.order_repository import DuplicateOrderError
from vibecoding_project.domain.orders import (
    OrderHeader,
    OrderItem,
    OrderValidationError,
    VersionState,
    amend_order,
    register_order,
)
from vibecoding_project.domain.request_flow import ConcurrentChangeError

D = Decimal
T1 = datetime(2026, 5, 11, 10, 0, tzinfo=timezone.utc)
T2 = datetime(2026, 5, 11, 15, 0, tzinfo=timezone.utc)
HEADER = OrderHeader("PO-1", "서울 본점", date(2026, 5, 14), "KRW")


def item(product="P001", qty="100", unit="kg", base="100", price="1200") -> OrderItem:
    return OrderItem(product, D(qty), unit, D(base), None if price is None else D(price))


class Factories:
    """호출 횟수를 세는 번호표. 이미 등록된 주문에서는 호출되지 않아야 한다."""

    def __init__(self):
        self.ids, self.numbers = count(1), count(1)
        self.calls = 0

    def new_id(self):
        self.calls += 1
        return f"o-{next(self.ids)}"

    def new_number(self):
        return f"SO-{next(self.numbers):03d}"


def register(repo, f=None, **changes):
    f = f or Factories()
    args = dict(request_id="req-1", customer_id="C001", header=HEADER, items=(item(),),
                idempotency_key="key-1", at=T1, new_order_id=f.new_id, new_order_number=f.new_number)
    args.update(changes)
    return register_order(repo, **args)


class OrderItemChecksTest(unittest.TestCase):
    def test_checks_default_to_empty_and_are_kept_with_the_item(self):
        self.assertEqual(item().checks, {})
        flagged = replace(item(), checks={"price_out_of_tolerance": "편차 12.50%"})
        result = register(MemoryOrderRepository(), items=(flagged,))
        self.assertEqual(result.order.current_version.items[0].checks, {"price_out_of_tolerance": "편차 12.50%"})


class RegisterOrderTest(unittest.TestCase):
    def test_first_registration_creates_version_one_as_current(self):
        result = register(MemoryOrderRepository())
        order = result.order
        self.assertTrue(result.created)
        self.assertEqual((order.order_id, order.order_number, order.request_id), ("o-1", "SO-001", "req-1"))
        self.assertEqual(order.current_version.version, 1)
        self.assertEqual(order.current_version.state, VersionState.CURRENT)
        self.assertEqual(order.current_version.items, (item(),))
        self.assertEqual(order.current_version.from_request_id, "req-1")
        self.assertEqual(order.current_version.created_at, T1)

    def test_same_key_again_returns_the_same_order_without_a_new_number(self):
        repo, f = MemoryOrderRepository(), Factories()
        first = register(repo, f)
        second = register(repo, f)
        self.assertFalse(second.created)
        self.assertEqual(second.order, first.order)
        self.assertEqual(f.calls, 1)
        self.assertEqual(len(repo.all()), 1)

    def test_invalid_input_is_refused_with_cause_and_hint(self):
        cases = {
            "items": dict(items=()),
            "quantity": dict(items=(item(qty="0"),)),
            "base_quantity": dict(items=(item(base="-1"),)),
            "currency": dict(header=OrderHeader("PO-1", None, None, None)),
            "customer": dict(customer_id=" "),
        }
        for name, changes in cases.items():
            with self.subTest(name):
                repo = MemoryOrderRepository()
                with self.assertRaises(OrderValidationError) as raised:
                    register(repo, **changes)
                self.assertIn("확인", str(raised.exception))
                self.assertEqual(repo.all(), [])

    def test_price_may_be_missing_but_not_negative(self):
        self.assertTrue(register(MemoryOrderRepository(), items=(item(price=None),)).created)
        with self.assertRaises(OrderValidationError):
            register(MemoryOrderRepository(), items=(item(price="-5"),))

    def test_one_request_cannot_have_two_orders(self):
        repo = MemoryOrderRepository()
        register(repo)
        with self.assertRaises(OrderValidationError) as raised:
            register(repo, idempotency_key="key-2")
        self.assertIn("req-1", str(raised.exception))
        self.assertEqual(len(repo.all()), 1)

    def test_concurrent_duplicate_key_returns_the_winner(self):
        class Racy(MemoryOrderRepository):
            def __init__(self):
                super().__init__()
                self.first = True

            def find_by_idempotency_key(self, key):
                if self.first:
                    self.first = False
                    register(self)  # 끼어든 같은 요청
                    return None
                return super().find_by_idempotency_key(key)

        repo = Racy()
        result = register(repo)
        self.assertFalse(result.created)
        self.assertEqual(len(repo.all()), 1)

    def test_repository_refuses_a_second_order_with_the_same_key_request_or_number(self):
        repo = MemoryOrderRepository()
        order = register(repo).order
        fresh = dict(order_id="o-9", idempotency_key="k9", request_id="r9", order_number="N9")
        taken = (
            ("idempotency_key", order.idempotency_key),
            ("request_id", order.request_id),
            ("order_number", order.order_number),
        )
        for column, value in taken:
            with self.subTest(column):
                with self.assertRaises(DuplicateOrderError):
                    repo.add(replace(order, **{**fresh, column: value}))


class AmendOrderTest(unittest.TestCase):
    def setUp(self):
        self.repo = MemoryOrderRepository()
        self.order = register(self.repo).order

    def amend(self, items=None, header=HEADER, request="req-2", at=T2):
        return amend_order(self.repo, self.order.order_id, items=items or (item(qty="150", base="150"),),
                           header=header, from_request_id=request, at=at)

    def test_new_version_is_current_and_old_one_is_kept_as_superseded(self):
        amended = self.amend()
        old, new = amended.versions
        self.assertEqual((old.version, old.state, old.items), (1, VersionState.SUPERSEDED, (item(),)))
        self.assertEqual((new.version, new.state, new.from_request_id, new.created_at), (2, VersionState.CURRENT, "req-2", T2))
        self.assertEqual(amended.current_version.items[0].quantity, D("150"))
        self.assertEqual(self.repo.get(self.order.order_id), amended)

    def test_exactly_one_current_version_after_many_amendments(self):
        for qty in ("110", "120", "130"):
            self.amend(items=(item(qty=qty, base=qty),))
        stored = self.repo.get(self.order.order_id)
        self.assertEqual([v.version for v in stored.versions], [1, 2, 3, 4])
        self.assertEqual([v.state for v in stored.versions], [VersionState.SUPERSEDED] * 3 + [VersionState.CURRENT])

    def test_amendment_without_any_change_is_refused(self):
        with self.assertRaises(OrderValidationError) as raised:
            self.amend(items=(item(),))
        self.assertIn("바뀐 곳", str(raised.exception))
        self.assertEqual(len(self.repo.get(self.order.order_id).versions), 1)

    def test_header_only_change_is_a_change(self):
        amended = self.amend(items=(item(),), header=OrderHeader("PO-1", "부산 지점", date(2026, 5, 14), "KRW"))
        self.assertEqual(amended.current_version.version, 2)

    def test_invalid_amendment_leaves_the_order_untouched(self):
        with self.assertRaises(OrderValidationError):
            self.amend(items=(item(qty="0"),))
        self.assertEqual(self.repo.get(self.order.order_id), self.order)

    def test_unknown_order_raises(self):
        with self.assertRaises(KeyError):
            amend_order(self.repo, "nope", items=(item(),), header=HEADER, from_request_id="r", at=T2)

    def test_stale_amendment_is_refused(self):
        stale = self.repo.get(self.order.order_id)
        amended = self.amend()
        with self.assertRaises(ConcurrentChangeError):
            self.repo.save_amendment(stale, amended)
        self.assertEqual(len(self.repo.get(self.order.order_id).versions), 2)


if __name__ == "__main__":
    unittest.main()
