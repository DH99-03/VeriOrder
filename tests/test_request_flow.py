import unittest
from datetime import datetime, timedelta, timezone

from vibecoding_project.adapters.memory_request_repository import MemoryRequestRepository
from vibecoding_project.domain.request import AiStage, IntakeRequest, RequestStatus
from vibecoding_project.domain.request_flow import (
    ConcurrentChangeError,
    TransitionError,
    change_status,
    record_processing_failure,
    transition,
)
from vibecoding_project.domain.roles import Actor, Role

T0 = datetime(2026, 5, 11, 9, 0, tzinfo=timezone.utc)
GENERAL = Actor("u-general", Role.GENERAL)
OTHER_GENERAL = Actor("u-other", Role.GENERAL)
ADMIN = Actor("u-admin", Role.ADMIN)
MANAGEMENT = Actor("u-boss", Role.MANAGEMENT)
SYSTEM = Actor("system", Role.SYSTEM)


def make_request(status: RequestStatus = RequestStatus.APPLIED, **changes) -> IntakeRequest:
    base = IntakeRequest(
        request_id="req-1",
        message_id="m1@sample.example",
        sender_address="buyer@sample.example",
        subject="주문",
        accepted_at=T0,
        status=RequestStatus.APPLIED,
        ai_stage=AiStage.CLASSIFIED,
        raw_eml=b"raw",
    )
    return IntakeRequest(**{**base.__dict__, "status": status, **changes})


class TransitionTest(unittest.TestCase):
    def test_general_can_approve_applied_request(self):
        result = transition(make_request(), RequestStatus.APPROVED, actor=GENERAL, at=T0)
        self.assertEqual(result.request.status, RequestStatus.APPROVED)
        entry = result.entry
        self.assertEqual((entry.from_status, entry.to_status), (RequestStatus.APPLIED, RequestStatus.APPROVED))
        self.assertEqual((entry.actor_id, entry.actor_role, entry.at), ("u-general", Role.GENERAL, T0))

    def test_only_general_can_approve_or_reject(self):
        for actor in (ADMIN, MANAGEMENT, SYSTEM):
            with self.assertRaises(TransitionError) as raised:
                transition(make_request(), RequestStatus.APPROVED, actor=actor, at=T0)
            self.assertIn("권한", str(raised.exception))
            with self.assertRaises(TransitionError):
                transition(make_request(), RequestStatus.REJECTED, actor=actor, at=T0, reason="사유")

    def test_reject_requires_reason(self):
        for reason in (None, "", "   "):
            with self.assertRaises(TransitionError) as raised:
                transition(make_request(), RequestStatus.REJECTED, actor=GENERAL, at=T0, reason=reason)
            self.assertIn("사유", str(raised.exception))

    def test_reject_with_reason_records_it(self):
        result = transition(make_request(), RequestStatus.REJECTED, actor=GENERAL, at=T0, reason="수량 오류")
        self.assertEqual(result.request.status, RequestStatus.REJECTED)
        self.assertEqual(result.entry.note, "수량 오류")

    def test_system_moves_approved_to_processing_but_general_cannot(self):
        approved = make_request(RequestStatus.APPROVED)
        result = transition(approved, RequestStatus.PROCESSING, actor=SYSTEM, at=T0)
        self.assertEqual(result.request.status, RequestStatus.PROCESSING)
        with self.assertRaises(TransitionError):
            transition(approved, RequestStatus.PROCESSING, actor=GENERAL, at=T0)

    def test_complete_requires_order_number(self):
        processing = make_request(RequestStatus.PROCESSING)
        for number in (None, "", " "):
            with self.assertRaises(TransitionError) as raised:
                transition(processing, RequestStatus.COMPLETED, actor=SYSTEM, at=T0, order_number=number)
            self.assertIn("주문 번호", str(raised.exception))
        result = transition(processing, RequestStatus.COMPLETED, actor=SYSTEM, at=T0, order_number="SO-100")
        self.assertEqual((result.request.status, result.request.order_number), (RequestStatus.COMPLETED, "SO-100"))

    def test_skipping_steps_is_refused(self):
        for target in (RequestStatus.COMPLETED, RequestStatus.PROCESSING):
            with self.assertRaises(TransitionError):
                transition(make_request(), target, actor=SYSTEM, at=T0, order_number="SO-1")

    def test_rejected_and_completed_requests_are_never_reopened(self):
        for status in (RequestStatus.REJECTED, RequestStatus.COMPLETED):
            for target in RequestStatus:
                with self.assertRaises(TransitionError) as raised:
                    transition(make_request(status), target, actor=GENERAL, at=T0, reason="r", order_number="n")
                self.assertIn("새로 신청", str(raised.exception))

    def test_same_status_is_not_a_transition(self):
        with self.assertRaises(TransitionError):
            transition(make_request(RequestStatus.APPROVED), RequestStatus.APPROVED, actor=GENERAL, at=T0)

    def test_same_input_gives_same_result(self):
        first = transition(make_request(), RequestStatus.APPROVED, actor=GENERAL, at=T0)
        second = transition(make_request(), RequestStatus.APPROVED, actor=GENERAL, at=T0)
        self.assertEqual(first, second)


class ProcessingFailureTest(unittest.TestCase):
    def test_failure_keeps_processing_status_and_records_reason(self):
        processing = make_request(RequestStatus.PROCESSING)
        result = record_processing_failure(processing, actor=SYSTEM, at=T0, reason="주문 API 시간 초과")
        self.assertEqual(result.request.status, RequestStatus.PROCESSING)
        self.assertEqual(result.entry.note, "주문 API 시간 초과")
        done = transition(result.request, RequestStatus.COMPLETED, actor=SYSTEM, at=T0, order_number="SO-1")
        self.assertEqual(done.request.status, RequestStatus.COMPLETED)

    def test_failure_outside_processing_is_refused(self):
        with self.assertRaises(TransitionError):
            record_processing_failure(make_request(), actor=SYSTEM, at=T0, reason="x")

    def test_failure_requires_reason(self):
        with self.assertRaises(TransitionError):
            record_processing_failure(make_request(RequestStatus.PROCESSING), actor=SYSTEM, at=T0, reason="")


class StoreTest(unittest.TestCase):
    def test_full_flow_records_one_history_line_per_change(self):
        store = MemoryRequestRepository()
        store.add(make_request(), at=T0)
        change_status(store, "req-1", RequestStatus.APPROVED, actor=GENERAL, at=T0 + timedelta(minutes=1))
        change_status(store, "req-1", RequestStatus.PROCESSING, actor=SYSTEM, at=T0 + timedelta(minutes=2))
        change_status(
            store, "req-1", RequestStatus.COMPLETED, actor=SYSTEM, at=T0 + timedelta(minutes=3), order_number="SO-9"
        )
        history = store.history("req-1")
        self.assertEqual(
            [entry.to_status for entry in history],
            [RequestStatus.APPLIED, RequestStatus.APPROVED, RequestStatus.PROCESSING, RequestStatus.COMPLETED],
        )
        self.assertEqual(store.get("req-1").order_number, "SO-9")

    def test_second_approval_is_refused_and_leaves_one_approval_line(self):
        store = MemoryRequestRepository()
        store.add(make_request(), at=T0)
        change_status(store, "req-1", RequestStatus.APPROVED, actor=GENERAL, at=T0)
        with self.assertRaises(TransitionError):
            change_status(store, "req-1", RequestStatus.APPROVED, actor=OTHER_GENERAL, at=T0)
        approvals = [e for e in store.history("req-1") if e.to_status == RequestStatus.APPROVED]
        self.assertEqual(len(approvals), 1)

    def test_stale_write_is_refused(self):
        store = MemoryRequestRepository()
        store.add(make_request(), at=T0)
        stale = store.get("req-1")
        change_status(store, "req-1", RequestStatus.APPROVED, actor=GENERAL, at=T0)
        result = transition(stale, RequestStatus.REJECTED, actor=OTHER_GENERAL, at=T0, reason="동시 처리")
        with self.assertRaises(ConcurrentChangeError):
            store.save_transition(stale, result.request, result.entry)
        self.assertEqual(store.get("req-1").status, RequestStatus.APPROVED)

    def test_ai_stage_change_does_not_block_a_status_change_or_get_overwritten(self):
        store = MemoryRequestRepository()
        store.add(make_request(), at=T0)
        stale = store.get("req-1")
        store.update_ai_stage("req-1", AiStage.EXTRACTED)
        result = transition(stale, RequestStatus.APPROVED, actor=GENERAL, at=T0)
        store.save_transition(stale, result.request, result.entry)
        saved = store.get("req-1")
        self.assertEqual(saved.status, RequestStatus.APPROVED)
        self.assertEqual(saved.ai_stage, AiStage.EXTRACTED)

    def test_history_returned_to_callers_cannot_change_the_record(self):
        store = MemoryRequestRepository()
        store.add(make_request(), at=T0)
        self.assertIsInstance(store.history("req-1"), tuple)

    def test_unknown_request_raises(self):
        with self.assertRaises(KeyError):
            change_status(MemoryRequestRepository(), "nope", RequestStatus.APPROVED, actor=GENERAL, at=T0)


if __name__ == "__main__":
    unittest.main()
