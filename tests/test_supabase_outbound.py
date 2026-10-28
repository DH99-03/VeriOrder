import json
import unittest
from datetime import datetime, timezone

from vibecoding_project.adapters.supabase_outbound_repository import SupabaseOutboundRepository
from vibecoding_project.adapters.supabase_rw import SupabaseRw
from vibecoding_project.domain.outbound import OutboundKind, OutboundMail, OutboundStatus
from vibecoding_project.domain.request_flow import ConcurrentChangeError

T1 = datetime(2026, 5, 11, 10, 0, tzinfo=timezone.utc)
ID, RID, USER = ("00000000-0000-4000-8000-00000000000%d" % n for n in (1, 2, 3))


def row(**changes):
    base = {"id": ID, "request_id": RID, "kind": "question", "to_address": "a@example.com", "subject": "확인 요청",
            "body": "수량을 알려 주세요", "created_by": "ai", "status": "pending", "approved_by": None, "approved_at": None,
            "sent_at": None, "failure_reason": None, "created_at": "2026-05-11T09:00:00+00:00"}
    return {**base, **changes}


def mail(**changes) -> OutboundMail:
    base = OutboundMail(ID, RID, OutboundKind.QUESTION, "a@example.com", "확인 요청", "수량을 알려 주세요", "ai", OutboundStatus.PENDING)
    from dataclasses import replace
    return replace(base, **changes)


class Fake:
    def __init__(self, replies):
        self.replies, self.calls = list(replies), []

    def __call__(self, method, url, headers, data):
        self.calls.append((method, url, data and json.loads(data)))
        return self.replies.pop(0)


def repo(*replies):
    fake = Fake(replies)
    return SupabaseOutboundRepository(SupabaseRw("https://x.supabase.co", "sb_secret_T", transport=fake)), fake


class OutboundRepositoryTest(unittest.TestCase):
    def test_add_inserts_a_pending_row_with_codes(self):
        store, fake = repo((201, [row()]))
        store.add(mail())
        _, url, body = fake.calls[0]
        self.assertTrue(url.endswith("/outbound_mails"))
        self.assertEqual((body["id"], body["kind"], body["status"], body["created_by"]), (ID, "question", "pending", "ai"))

    def test_get_maps_the_row_and_missing_is_key_error(self):
        store, _ = repo((200, [row(status="rejected", failure_reason="수량 오류", approved_by=USER, approved_at="2026-05-11T10:00:00+00:00")]),
                        (200, []))
        got = store.get(ID)
        self.assertEqual((got.status, got.reason, got.decided_by, got.decided_at), (OutboundStatus.REJECTED, "수량 오류", USER, T1))
        with self.assertRaises(KeyError):
            store.get(ID)

    def test_pending_asks_for_creation_order(self):
        store, fake = repo((200, [row()]))
        self.assertEqual([m.outbound_id for m in store.pending()], [ID])
        self.assertIn("status=eq.pending", fake.calls[0][1])
        self.assertIn("order=created_at.asc", fake.calls[0][1])

    def test_save_changes_only_if_the_status_is_still_what_the_caller_read(self):
        store, fake = repo((200, [row(status="approved")]))
        store.save(mail(), mail(status=OutboundStatus.APPROVED, decided_by=USER, decided_at=T1))
        method, url, body = fake.calls[0]
        self.assertEqual(method, "PATCH")
        self.assertIn("status=eq.pending", url)
        self.assertEqual((body["status"], body["approved_by"], body["failure_reason"]), ("approved", USER, None))

    def test_save_raises_concurrent_change_when_someone_else_changed_it_first(self):
        store, _ = repo((200, []), (200, [row(status="rejected")]))
        with self.assertRaises(ConcurrentChangeError):
            store.save(mail(), mail(status=OutboundStatus.APPROVED, decided_by=USER, decided_at=T1))

    def test_save_of_a_deleted_mail_is_key_error(self):
        store, _ = repo((200, []), (200, []))
        with self.assertRaises(KeyError):
            store.save(mail(), mail(status=OutboundStatus.APPROVED, decided_by=USER, decided_at=T1))


if __name__ == "__main__":
    unittest.main()
