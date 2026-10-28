import unittest
from dataclasses import replace
from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import uuid4

from tests.live_supabase import dev_client_rw, live_owner_id, skip_unless_live
from vibecoding_project.adapters.supabase_catalog import load_catalog_from_db
from vibecoding_project.adapters.supabase_order_repository import SupabaseOrderRepository, next_order_number
from vibecoding_project.adapters.supabase_outbound_repository import SupabaseOutboundRepository
from vibecoding_project.domain.order_repository import DuplicateOrderError
from vibecoding_project.domain.orders import OrderHeader, OrderItem, amend_order, register_order
from vibecoding_project.domain.outbound import OutboundKind, OutboundStatus
from vibecoding_project.domain.request_flow import ConcurrentChangeError

NOW = datetime(2026, 5, 11, 10, 0, tzinfo=timezone.utc)
HEADER = OrderHeader("PO-LIVE", "서울 본점", date(2026, 5, 14), "KRW")


@skip_unless_live
class LiveOrdersTest(unittest.TestCase):
    """시험용 DB에 시험용 메일·요청을 만들어 주문·발송 저장소를 실제로 겨룬다. 주문·발송은 끝나면 지우지만, 요청 줄은 추가만 되는 요청 기록(request_events)이 붙어 지울 수 없어 시험용 DB에 남는다."""

    def setUp(self):
        self.rest = dev_client_rw()
        catalog = load_catalog_from_db(self.rest)
        self.customer, self.product = catalog.customers[0].id, catalog.products[0].id
        self.request_ids = []
        self.owner = live_owner_id()

    def tearDown(self):
        for request_id in self.request_ids:
            for order in self.rest.select("orders", select="id,order_versions(id)", request_id=f"eq.{request_id}"):
                for version in order["order_versions"]:
                    self.rest.delete("order_items", order_version_id=f"eq.{version['id']}")
                self.rest.delete("order_versions", order_id=f"eq.{order['id']}")
                self.rest.delete("orders", id=f"eq.{order['id']}")
            self.rest.delete("outbound_mails", request_id=f"eq.{request_id}")

    def new_request(self) -> str:
        mail_row = self.rest.insert("mail_messages", {"message_id": f"live-{uuid4()}@test", "source": "upload",
                                                      "from_address": "live@example.com", "subject": "시험"})[0]
        request_row = self.rest.insert("requests", {"mail_message_id": mail_row["id"], "customer_id": self.customer, "owner_id": self.owner})[0]
        self.request_ids.append(request_row["id"])
        return request_row["id"]

    def item(self, qty="100", price="1200") -> OrderItem:
        return OrderItem(self.product, Decimal(qty), "kg", Decimal(qty), Decimal(price), checks={"note": "시험"})

    def test_register_is_idempotent_and_amendment_keeps_the_old_version(self):
        request_id, key = self.new_request(), f"live-{uuid4()}"
        repo = SupabaseOrderRepository(self.rest)
        args = dict(request_id=request_id, customer_id=self.customer, header=HEADER, items=[self.item(), self.item("5", "300")],
                    idempotency_key=key, at=NOW, new_order_id=lambda: str(uuid4()), new_order_number=next_order_number(self.rest))
        first = register_order(repo, **args)
        again = register_order(repo, **args)
        self.assertTrue(first.created)
        self.assertFalse(again.created)
        self.assertEqual(again.order, first.order)  # 읽어 온 값이 저장한 값과 같다(항목 순서, 소수, 시각, 날짜)

        amended = amend_order(repo, first.order.order_id, items=[self.item("80")], header=HEADER, from_request_id=request_id, at=NOW)
        stored = repo.get(first.order.order_id)
        self.assertEqual(stored, amended)
        self.assertEqual([v.version for v in stored.versions], [1, 2])
        self.assertEqual(len(stored.versions[0].items), 2)

    def test_stale_amendment_is_a_concurrent_change_and_duplicate_add_is_refused(self):
        request_id = self.new_request()
        repo = SupabaseOrderRepository(self.rest)
        order = register_order(repo, request_id=request_id, customer_id=self.customer, header=HEADER, items=[self.item()],
                               idempotency_key=f"live-{uuid4()}", at=NOW, new_order_id=lambda: str(uuid4()),
                               new_order_number=next_order_number(self.rest)).order
        stale = repo.get(order.order_id)
        amend_order(repo, order.order_id, items=[self.item("80")], header=HEADER, from_request_id=request_id, at=NOW)
        with self.assertRaises(ConcurrentChangeError):
            repo.save_amendment(stale, replace(stale, versions=stale.versions))
        with self.assertRaises(DuplicateOrderError):
            repo.add(order)

    def test_outbound_status_changes_only_from_the_status_that_was_read(self):
        request_id = self.new_request()
        repo = SupabaseOutboundRepository(self.rest)
        from vibecoding_project.domain.outbound import queue_draft
        draft = queue_draft(repo, request_id=request_id, kind=OutboundKind.QUESTION, to_address="a@example.com",
                            subject="확인", body="수량?", created_by="ai", new_id=lambda: str(uuid4()))
        self.assertIn(draft.outbound_id, [m.outbound_id for m in repo.pending()])
        sent = replace(draft, status=OutboundStatus.FAILED, sent_at=None, reason="서버 연결 실패")
        repo.save(draft, sent)
        self.assertEqual(repo.get(draft.outbound_id), sent)
        with self.assertRaises(ConcurrentChangeError):
            repo.save(draft, replace(draft, status=OutboundStatus.REJECTED, reason="x"))


if __name__ == "__main__":
    unittest.main()
