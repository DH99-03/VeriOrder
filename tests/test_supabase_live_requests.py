import unittest
from dataclasses import replace
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from tests.live_supabase import dev_client_rw, live_owner_id, skip_unless_live
from vibecoding_project.adapters.supabase_catalog import load_catalog_from_db
from vibecoding_project.adapters.supabase_order_repository import SupabaseOrderRepository, next_order_number
from vibecoding_project.adapters.supabase_request_repository import SupabaseRequestRepository
from vibecoding_project.adapters.supabase_rest import SupabaseError
from vibecoding_project.domain.orders import OrderHeader, OrderItem, register_order
from vibecoding_project.domain.request import AiStage, IntakeRequest, RequestStatus
from vibecoding_project.domain.request_flow import ConcurrentChangeError, HistoryEntry
from vibecoding_project.domain.request_repository import AttachmentOutcome, DuplicateMessageError, ExtractionRecord
from vibecoding_project.domain.roles import Role

NOW = datetime(2026, 5, 11, 10, 0, tzinfo=timezone.utc)
S = RequestStatus


@skip_unless_live
class LiveRequestsTest(unittest.TestCase):
    """시험용 DB에 시험용 요청을 접수해 요청 저장소를 실제로 겨룬다. 요청 줄은 지울 수 없어(요청 기록은 추가만) 남는다."""

    def setUp(self):
        self.rest = dev_client_rw()
        self.repo = SupabaseRequestRepository(self.rest)
        self.owner = live_owner_id()
        self.raw = f"Message-ID: <x>\r\nSubject: 시험\r\n\r\n안녕 {uuid4()}".encode("utf-8")

    def new_request(self) -> IntakeRequest:
        request = IntakeRequest(str(uuid4()), f"live-{uuid4()}@test", "Live@Example.com", "시험 주문", NOW, S.APPLIED,
                                AiStage.CLASSIFIED, self.raw, None, NOW, None, "본문", "upload", self.owner)
        self.repo.add(request, at=NOW)
        return request

    def test_add_roundtrips_raw_and_first_history_and_refuses_a_duplicate_message(self):
        request = self.new_request()
        self.assertEqual(self.repo.find_by_message_id(request.message_id), request)
        self.assertEqual(self.repo.get(request.request_id).raw_eml, self.raw)  # 원문이 바이트 그대로 돌아온다
        first, = self.repo.history(request.request_id)
        self.assertEqual((first.from_status, first.to_status, first.actor_role, first.actor_id, first.note),
                         (None, S.APPLIED, Role.SYSTEM, "system", "접수"))
        with self.assertRaises(DuplicateMessageError):
            self.repo.add(replace(request, request_id=str(uuid4())), at=NOW)
        with self.assertRaises(KeyError):
            self.repo.get(str(uuid4()))

    def test_extraction_attachments_stage_and_po_lookup(self):
        request = self.new_request()
        po = f"PO-{uuid4().hex[:6]}"
        record = ExtractionRecord(NOW, "claude-test", "ok", {"po_number": {"value": po}})
        self.repo.save_extraction(request.request_id, record)
        self.repo.save_extraction(request.request_id, ExtractionRecord(NOW.replace(hour=11), "claude-test", "failed", {}))
        self.assertEqual(self.repo.extractions(request.request_id)[0], record)
        found = self.repo.find_by_po_number("live@example.com", po.lower())
        self.assertEqual([r.request_id for r in found], [request.request_id])

        first = (AttachmentOutcome("a.pdf", True, "", "application/pdf", 10), AttachmentOutcome("b.xlsx", False, "손상"))
        self.repo.save_attachments(request.request_id, first)
        self.assertEqual(self.repo.attachments(request.request_id), first)
        self.repo.save_attachments(request.request_id, first[:1])
        self.assertEqual(self.repo.attachments(request.request_id), first[:1])  # 최근 결과로 바뀐다

        self.repo.update_ai_stage(request.request_id, AiStage.WAITING_FOR_ANSWER)
        self.assertEqual(self.repo.get(request.request_id).ai_stage, AiStage.WAITING_FOR_ANSWER)
        with self.assertRaises(KeyError):
            self.repo.update_ai_stage(str(uuid4()), AiStage.EXTRACTED)

    def test_system_transitions_complete_only_with_an_order_and_humans_only_approve(self):
        request = self.new_request()
        entry = HistoryEntry(request.request_id, S.APPLIED, S.APPROVED, "system", Role.SYSTEM, NOW, "")
        with self.assertRaises(SupabaseError) as caught:  # 서버 키(시스템)는 승인할 수 없다
            self.repo.save_transition(request, replace(request, status=S.APPROVED), entry)
        self.assertEqual(caught.exception.reason, "forbidden")

        self.rest.patch("requests", {"status": "approved"}, id=f"eq.{request.request_id}")  # 사람의 승인 대신 시험용으로 직접 설정
        approved = self.repo.get(request.request_id)
        processing = replace(approved, status=S.PROCESSING)
        self.repo.save_transition(approved, processing, HistoryEntry(request.request_id, S.APPROVED, S.PROCESSING, "system", Role.SYSTEM, NOW, ""))
        with self.assertRaises(ConcurrentChangeError):  # 이미 처리 중으로 바뀐 뒤 같은 변경을 다시 하면
            self.repo.save_transition(approved, processing, HistoryEntry(request.request_id, S.APPROVED, S.PROCESSING, "system", Role.SYSTEM, NOW, ""))

        done = replace(processing, status=S.COMPLETED)
        to_done = HistoryEntry(request.request_id, S.PROCESSING, S.COMPLETED, "system", Role.SYSTEM, NOW, "")
        from vibecoding_project.domain.request_flow import TransitionError
        with self.assertRaises(TransitionError):  # 주문 없이는 완료할 수 없다
            self.repo.save_transition(processing, done, to_done)
        self.repo.save_transition(processing, replace(processing), replace(to_done, to_status=S.PROCESSING, from_status=S.PROCESSING, note="등록 실패"))

        catalog = load_catalog_from_db(self.rest)
        item = OrderItem(catalog.products[0].id, Decimal("1"), "kg", Decimal("1"), Decimal("1200"))
        register_order(SupabaseOrderRepository(self.rest), request_id=request.request_id, customer_id=catalog.customers[0].id,
                       header=OrderHeader(None, None, None, "KRW"), items=[item], idempotency_key=f"live-{uuid4()}", at=NOW,
                       new_order_id=lambda: str(uuid4()), new_order_number=next_order_number(self.rest))
        self.repo.save_transition(processing, done, to_done)
        finished = self.repo.get(request.request_id)
        self.assertEqual((finished.status, finished.order_number is not None), (S.COMPLETED, True))
        statuses = [(h.from_status, h.to_status) for h in self.repo.history(request.request_id)]
        self.assertEqual(statuses[-1], (S.PROCESSING, S.COMPLETED))
        self.assertIn("등록 실패", [h.note for h in self.repo.history(request.request_id)])


if __name__ == "__main__":
    unittest.main()
