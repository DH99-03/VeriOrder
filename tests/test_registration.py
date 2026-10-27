import unittest
from datetime import date, datetime, timezone
from decimal import Decimal
from itertools import count

from vibecoding_project.adapters.memory_order_repository import MemoryOrderRepository
from vibecoding_project.adapters.memory_request_repository import MemoryRequestRepository
from vibecoding_project.domain.registration import run_registration
from vibecoding_project.domain.orders import OrderHeader, OrderItem
from vibecoding_project.domain.request import AiStage, IntakeRequest, RequestStatus
from vibecoding_project.domain.request_flow import TransitionError, change_status
from vibecoding_project.domain.roles import Actor, Role

D = Decimal
T0 = datetime(2026, 5, 11, 9, 0, tzinfo=timezone.utc)
T1 = datetime(2026, 5, 11, 10, 0, tzinfo=timezone.utc)
GENERAL = Actor("u-general", Role.GENERAL)
SYSTEM = Actor("system", Role.SYSTEM)
HEADER = OrderHeader("PO-1", "서울 본점", date(2026, 5, 14), "KRW")
ITEMS = (OrderItem("P001", D("100"), "kg", D("100"), D("1200")),)


def processing_request(requests: MemoryRequestRepository) -> str:
    requests.add(
        IntakeRequest("req-1", "m1@sample.example", "buyer@sample.example", "주문", T0,
                      RequestStatus.APPLIED, AiStage.EXTRACTED, b"raw"),
        at=T0,
    )
    change_status(requests, "req-1", RequestStatus.APPROVED, actor=GENERAL, at=T0)
    change_status(requests, "req-1", RequestStatus.PROCESSING, actor=SYSTEM, at=T0)
    return "req-1"


def register(requests, orders, **changes):
    numbers = count(1)
    args = dict(customer_id="C001", header=HEADER, items=ITEMS, idempotency_key="key-1", at=T1,
                new_order_id=lambda: f"o-{next(numbers)}", new_order_number=lambda: f"SO-{next(numbers):03d}")
    args.update(changes)
    return run_registration(requests, orders, "req-1", **args)


class RunRegistrationTest(unittest.TestCase):
    def setUp(self):
        self.requests, self.orders = MemoryRequestRepository(), MemoryOrderRepository()
        processing_request(self.requests)

    def test_success_creates_the_order_and_completes_the_request_with_its_number(self):
        outcome = register(self.requests, self.orders)
        self.assertTrue(outcome.ok)
        request = self.requests.get("req-1")
        self.assertEqual(request.status, RequestStatus.COMPLETED)
        self.assertEqual(request.order_number, outcome.order.order_number)
        last = self.requests.history("req-1")[-1]
        self.assertEqual((last.from_status, last.to_status, last.actor_role, last.at),
                         (RequestStatus.PROCESSING, RequestStatus.COMPLETED, Role.SYSTEM, T1))

    def test_calling_again_with_the_same_key_changes_nothing(self):
        first = register(self.requests, self.orders)
        lines_before = len(self.requests.history("req-1"))
        second = register(self.requests, self.orders)
        self.assertTrue(second.ok)
        self.assertEqual(second.order, first.order)
        self.assertEqual(len(self.orders.all()), 1)
        self.assertEqual(len(self.requests.history("req-1")), lines_before)

    def test_invalid_input_keeps_processing_and_records_the_failure(self):
        outcome = register(self.requests, self.orders, items=())
        self.assertFalse(outcome.ok)
        self.assertIsNone(outcome.order)
        self.assertIn("확인", outcome.error)
        self.assertEqual(self.requests.get("req-1").status, RequestStatus.PROCESSING)
        last = self.requests.history("req-1")[-1]
        self.assertEqual((last.from_status, last.to_status), (RequestStatus.PROCESSING, RequestStatus.PROCESSING))
        self.assertEqual(last.note, outcome.error)
        self.assertEqual(self.orders.all(), [])

    def test_retry_after_a_failure_can_still_complete(self):
        register(self.requests, self.orders, items=())
        outcome = register(self.requests, self.orders)
        self.assertTrue(outcome.ok)
        self.assertEqual(self.requests.get("req-1").status, RequestStatus.COMPLETED)

    def test_only_processing_requests_can_be_registered(self):
        applied = MemoryRequestRepository()
        applied.add(IntakeRequest("req-1", "m2@sample.example", "b@sample.example", "주문", T0,
                                  RequestStatus.APPLIED, AiStage.EXTRACTED, b"raw"), at=T0)
        with self.assertRaises(TransitionError) as raised:
            register(applied, MemoryOrderRepository())
        self.assertIn("처리 중", str(raised.exception))

    def test_a_rejected_request_cannot_be_registered(self):
        rejected = MemoryRequestRepository()
        rejected.add(IntakeRequest("req-1", "m3@sample.example", "b@sample.example", "주문", T0,
                                   RequestStatus.APPLIED, AiStage.EXTRACTED, b"raw"), at=T0)
        change_status(rejected, "req-1", RequestStatus.REJECTED, actor=GENERAL, at=T0, reason="수량 오류")
        with self.assertRaises(TransitionError):
            register(rejected, MemoryOrderRepository())

    def test_unknown_request_raises(self):
        with self.assertRaises(KeyError):
            run_registration(self.requests, self.orders, "nope", customer_id="C001", header=HEADER, items=ITEMS,
                             idempotency_key="k", at=T1, new_order_id=lambda: "o", new_order_number=lambda: "n")


if __name__ == "__main__":
    unittest.main()
