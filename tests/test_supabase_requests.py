import json
import unittest
from datetime import datetime, timezone

from vibecoding_project.adapters.supabase_request_repository import SupabaseRequestRepository
from vibecoding_project.adapters.supabase_rest import SupabaseError
from vibecoding_project.adapters.supabase_rw import SupabaseRw
from vibecoding_project.domain.request import AiStage, IntakeRequest, RequestStatus
from vibecoding_project.domain.request_flow import ConcurrentChangeError, HistoryEntry, TransitionError
from vibecoding_project.domain.request_repository import AttachmentOutcome, DuplicateMessageError, ExtractionRecord
from vibecoding_project.domain.roles import Role

T1 = datetime(2026, 5, 11, 10, 0, tzinfo=timezone.utc)
RID, MID = "00000000-0000-4000-8000-000000000001", "00000000-0000-4000-8000-000000000002"
OWNER = "00000000-0000-4000-8000-0000000000aa"
RAW = "From: a@example.com\r\n\r\n안녕".encode("utf-8")
S = RequestStatus


def request(status=S.APPLIED, **changes) -> IntakeRequest:
    base = IntakeRequest(RID, "m1@example.com", "a@example.com", "주문", T1, status, AiStage.CLASSIFIED, RAW,
                         None, T1, None, "본문", "upload", OWNER)
    from dataclasses import replace
    return replace(base, **changes)


def request_row(status="requested", extractions=(), order=None):
    return {"id": RID, "owner_id": OWNER, "status": status, "ai_stage": "classified", "created_at": "2026-05-11T10:00:00+00:00",
            "mail_messages": {"id": MID, "message_id": "m1@example.com", "from_address": "a@example.com", "subject": "주문",
                              "in_reply_to": None, "body_text": "본문", "source": "upload", "raw_path": f"{MID}/original.eml",
                              "received_at": "2026-05-11T10:00:00+00:00"},
            "orders": order, "extractions": list(extractions)}


class Router:
    """주소에 들어 있는 조각으로 응답을 고른다. 부르면 기록한다."""

    def __init__(self, routes, storage=None):
        self.routes, self.calls, self.storage_calls, self.storage = routes, [], [], storage or {}

    def rest(self, method, url, headers, data):
        self.calls.append((method, url, data and json.loads(data)))
        for part, reply in self.routes:
            if part in url:
                return reply
        raise AssertionError(f"예상하지 못한 호출: {method} {url}")

    def raw(self, method, url, headers, data):
        self.storage_calls.append((method, url, data))
        return self.storage.get(method, (200, b""))


def repo(*routes, storage=None):
    router = Router(routes, storage)
    client = SupabaseRw("https://x.supabase.co", "sb_secret_T", transport=router.rest, storage_transport=router.raw)
    return SupabaseRequestRepository(client, new_id=lambda: MID), router


class AddTest(unittest.TestCase):
    def test_raw_is_uploaded_first_then_the_request_is_saved_in_one_db_call(self):
        store, router = repo(("/rpc/add_request", (200, {})))
        store.add(request(), at=T1)
        self.assertEqual(router.storage_calls[0][:2], ("POST", f"https://x.supabase.co/storage/v1/object/mail-raw/{MID}/original.eml"))
        self.assertEqual(router.storage_calls[0][2], RAW)
        payload = router.calls[0][2]["p_request"]
        self.assertEqual((payload["request_id"], payload["mail_id"], payload["status"], payload["ai_stage"], payload["source"]),
                         (RID, MID, "requested", "classified", "upload"))
        self.assertEqual((payload["raw_path"], payload["accepted_at"]), (f"{MID}/original.eml", "2026-05-11T10:00:00+00:00"))
        self.assertEqual(payload["owner_id"], OWNER)

    def test_a_request_without_an_owner_is_refused_before_anything_is_sent(self):
        store, router = repo()
        with self.assertRaises(ValueError) as caught:
            store.add(request(owner_id=None), at=T1)
        self.assertIn("담당자", str(caught.exception))
        self.assertEqual((router.calls, router.storage_calls), ([], []))

    def test_unknown_owner_maps_to_a_clear_error(self):
        store, _ = repo(("/rpc/add_request", (409, {"code": "23503", "message": "invalid_reference: 접수하는 담당자를 찾을 수 없습니다."})))
        with self.assertRaises(SupabaseError):
            store.add(request(), at=T1)

    def test_duplicate_message_id_maps_to_the_domain_error(self):
        store, _ = repo(("/rpc/add_request", (400, {"code": "23505", "message": "duplicate_message: 이미"})))
        with self.assertRaises(DuplicateMessageError):
            store.add(request(), at=T1)

    def test_naive_time_is_refused_before_anything_is_sent(self):
        store, router = repo()
        with self.assertRaises(ValueError):
            store.add(request(accepted_at=datetime(2026, 5, 11)), at=T1)
        self.assertEqual((router.calls, router.storage_calls), ([], []))


class ReadTest(unittest.TestCase):
    def test_row_becomes_the_request_with_raw_from_storage_and_order_number(self):
        store, router = repo(("/requests", (200, [request_row("done", order={"order_no": "SO-000001"})])),
                             storage={"GET": (200, RAW)})
        found = store.find_by_message_id("m1@example.com")
        self.assertEqual(found, request(S.COMPLETED, order_number="SO-000001"))
        self.assertIn("message_id", router.calls[0][1])

    def test_unprocessed_asks_for_this_owners_classified_applied_requests_oldest_first_with_a_limit(self):
        store, router = repo(("/requests", (200, [request_row()])), storage={"GET": (200, RAW)})
        found = store.unprocessed(OWNER, 3)
        self.assertEqual([r.request_id for r in found], [RID])
        url = router.calls[0][1]
        for part in (f"owner_id=eq.{OWNER}", "ai_stage=eq.classified", "status=eq.requested", "order=created_at.asc", "limit=3", "raw_path=not.is.null"):
            self.assertIn(part, url)

    def test_a_request_whose_raw_file_is_gone_is_still_found_with_empty_raw(self):
        # 2026-10-29 운영: 원문 파일이 사라진 접수 건 때문에 Gmail 수신이 매번 500으로 멈췄다
        gone = (404, b'{"statusCode":"404","error":"not_found","message":"Object not found"}')
        store, _ = repo(("/requests", (200, [request_row()])), storage={"GET": gone})
        found = store.find_by_message_id("m1@example.com")
        self.assertEqual((found.request_id, found.raw_eml), (RID, b""))

    def test_other_storage_errors_are_not_hidden(self):
        denied = (403, b'{"statusCode":"403","error":"forbidden","message":"denied"}')
        store, _ = repo(("/requests", (200, [request_row()])), storage={"GET": denied})
        with self.assertRaises(SupabaseError):
            store.find_by_message_id("m1@example.com")

    def test_missing_is_none_for_find_and_key_error_for_get(self):
        store, _ = repo(("/requests", (200, [])))
        self.assertIsNone(store.find_by_message_id("none"))
        with self.assertRaises(KeyError):
            store.get(RID)

    def test_history_maps_system_actor_and_reason(self):
        rows = [{"from_status": None, "to_status": "requested", "actor_id": None, "actor_role": "system",
                 "reason": "접수", "created_at": "2026-05-11T10:00:00+00:00"},
                {"from_status": "requested", "to_status": "rejected", "actor_id": MID, "actor_role": "general",
                 "reason": "사유", "created_at": "2026-05-11T11:00:00+00:00"}]
        store, _ = repo(("/request_events", (200, rows)))
        first, second = store.history(RID)
        self.assertEqual(first, HistoryEntry(RID, None, S.APPLIED, "system", Role.SYSTEM, T1, "접수"))
        self.assertEqual((second.actor_id, second.actor_role, second.to_status), (MID, Role.GENERAL, S.REJECTED))


class TransitionTest(unittest.TestCase):
    entry = HistoryEntry(RID, S.APPLIED, S.REJECTED, MID, Role.GENERAL, T1, "수량 오류")

    def test_transition_is_one_db_function_call_with_the_reason(self):
        store, router = repo(("/rpc/transition_request", (200, {})))
        store.save_transition(request(), request(S.REJECTED), self.entry)
        self.assertEqual(router.calls[0][2], {"p_request_id": RID, "p_to": "rejected", "p_reason": "수량 오류"})

    def test_processing_failure_uses_the_failure_function(self):
        entry = HistoryEntry(RID, S.PROCESSING, S.PROCESSING, "system", Role.SYSTEM, T1, "등록 실패")
        store, router = repo(("/rpc/record_processing_failure", (200, {})))
        store.save_transition(request(S.PROCESSING), request(S.PROCESSING), entry)
        self.assertEqual(router.calls[0][2], {"p_request_id": RID, "p_reason": "등록 실패"})

    def test_db_concurrent_change_maps_to_the_domain_error(self):
        store, _ = repo(("/rpc/transition_request", (400, {"code": "P0001", "message": "concurrent_change: 먼저"})))
        with self.assertRaises(ConcurrentChangeError):
            store.save_transition(request(), request(S.REJECTED), self.entry)

    def test_invalid_transition_after_someone_else_changed_it_is_a_concurrent_change(self):
        store, _ = repo(("/rpc/transition_request", (400, {"code": "22023", "message": "invalid_transition: x"})),
                        ("/requests", (200, [request_row("approved")])), storage={"GET": (200, RAW)})
        with self.assertRaises(ConcurrentChangeError):
            store.save_transition(request(), request(S.REJECTED), self.entry)

    def test_invalid_transition_with_the_same_status_is_a_transition_error(self):
        store, _ = repo(("/rpc/transition_request", (400, {"code": "22023", "message": "invalid_transition: x"})),
                        ("/requests", (200, [request_row("requested")])), storage={"GET": (200, RAW)})
        with self.assertRaises(TransitionError):
            store.save_transition(request(), request(S.REJECTED), self.entry)

    def test_reason_and_order_requirements_map_to_transition_error(self):
        for reason in ("reason_required", "order_required"):
            with self.subTest(reason):
                store, _ = repo(("/rpc/transition_request", (400, {"code": "22023", "message": f"{reason}: x"})))
                with self.assertRaises(TransitionError):
                    store.save_transition(request(), request(S.REJECTED), self.entry)

    def test_forbidden_is_not_swallowed(self):
        store, _ = repo(("/rpc/transition_request", (403, {"code": "42501", "message": "forbidden: 역할"})))
        with self.assertRaises(SupabaseError):
            store.save_transition(request(), request(S.REJECTED), self.entry)


class SmallWritesTest(unittest.TestCase):
    def test_ai_stage_is_a_filtered_patch(self):
        store, router = repo(("/requests", (200, [{"id": RID}])))
        store.update_ai_stage(RID, AiStage.WAITING_FOR_ANSWER)
        method, url, body = router.calls[0]
        self.assertEqual((method, body), ("PATCH", {"ai_stage": "awaiting_reply"}))
        self.assertIn(f"id=eq.{RID}", url)

    def test_ai_stage_of_a_missing_request_is_key_error(self):
        store, _ = repo(("/requests", (200, [])))
        with self.assertRaises(KeyError):
            store.update_ai_stage(RID, AiStage.EXTRACTED)

    def test_extraction_is_appended_and_listed_in_order(self):
        record = ExtractionRecord(T1, "claude-x", "ok", {"po_number": {"value": "PO-1"}})
        store, router = repo(("/extractions", (200, [{"created_at": "2026-05-11T10:00:00+00:00", "model": "claude-x",
                                                     "status": "ok", "raw_json": {"po_number": {"value": "PO-1"}}}])))
        store.save_extraction(RID, record)
        self.assertEqual(router.calls[0][2], {"request_id": RID, "raw_json": record.raw_json, "model": "claude-x",
                                              "status": "ok", "created_at": "2026-05-11T10:00:00+00:00"})
        self.assertEqual(store.extractions(RID), (record,))
        self.assertIn("order=created_at.asc", router.calls[1][1])

    def test_attachments_are_replaced_by_the_latest_result(self):
        outcomes = (AttachmentOutcome("a.pdf", True, "", "application/pdf", 10), AttachmentOutcome("b.xlsx", False, "손상"))
        rows = [{"filename": "a.pdf", "readable": True, "read_error": None, "mime_type": "application/pdf", "size_bytes": 10},
                {"filename": "b.xlsx", "readable": False, "read_error": "손상", "mime_type": None, "size_bytes": None}]
        store, router = repo(("/requests", (200, [{"mail_message_id": MID}])), ("/mail_attachments", (200, rows)))
        store.save_attachments(RID, outcomes)
        methods = [c[0] for c in router.calls if "/mail_attachments" in c[1]]
        self.assertEqual(methods, ["DELETE", "POST"])
        self.assertEqual(store.attachments(RID), outcomes)


class PoNumberTest(unittest.TestCase):
    def test_latest_ok_extraction_decides_and_case_and_spaces_are_ignored(self):
        old = {"created_at": "2026-05-11T09:00:00+00:00", "status": "ok", "raw_json": {"po_number": {"value": "PO-OLD"}}}
        new = {"created_at": "2026-05-11T10:00:00+00:00", "status": "ok", "raw_json": {"po_number": {"value": "po-1  "}}}
        failed = {"created_at": "2026-05-11T11:00:00+00:00", "status": "failed", "raw_json": {}}
        store, router = repo(("/requests", (200, [request_row(extractions=[old, new, failed])])), storage={"GET": (200, RAW)})
        found = store.find_by_po_number("A@Example.com", "PO-1")
        self.assertEqual([r.request_id for r in found], [RID])
        self.assertIn("from_address", router.calls[0][1])
        self.assertEqual(store.find_by_po_number("a@example.com", "PO-OLD"), ())


if __name__ == "__main__":
    unittest.main()
