import re
import unittest
from datetime import datetime, timezone
from uuid import uuid4

from tests.live_supabase import ROOT, URL, dev_client_rw, ensure_login, skip_unless_live
from tests.test_workflow import NORMAL, ScriptedModel
from vibecoding_project.adapters.env_file import read_setting
from vibecoding_project.adapters.supabase_catalog import load_catalog_from_db
from vibecoding_project.adapters.supabase_request_repository import SupabaseRequestRepository
from vibecoding_project.adapters.supabase_rest import SupabaseError
from vibecoding_project.adapters.supabase_rw import SupabaseRw
from vibecoding_project.domain.request import RequestStatus
from vibecoding_project.domain.request_flow import transition
from vibecoding_project.domain.roles import Actor, Role
from vibecoding_project.entrypoints.auth import authenticate
from vibecoding_project.entrypoints.composition import build_workflow_context, decide_dependencies, register_dependencies
from vibecoding_project.entrypoints.decide import decide
from vibecoding_project.entrypoints.http import HttpRequest, dispatch
from vibecoding_project.entrypoints.register import register
from vibecoding_project.entrypoints.upload import UploadDependencies, upload

import json

NOW = datetime.now(timezone.utc)


def setting(name):
    return read_setting(name, ROOT)


def call(handler, deps, token, payload=None, raw=None):
    body = raw if raw is not None else json.dumps(payload).encode()
    return dispatch(lambda r: handler(r, deps), HttpRequest("POST", {"authorization": f"Bearer {token}"}, body, setting))


@skip_unless_live
class LiveFlowTest(unittest.TestCase):
    """시험용 DB에서 로그인 사용자 토큰으로 접수 → 승인 → 등록 → 완료를 끝까지 돌린다(추출 모델만 가짜)."""

    @classmethod
    def setUpClass(cls):
        cls.rest = dev_client_rw()
        cls.general_id, cls.general = ensure_login("live-test-general@example.com", "general")
        cls.admin_id, cls.admin = ensure_login("live-test-admin@example.com", "admin")
        cls.other_id, cls.other = ensure_login("live-test-general2@example.com", "general")

    def upload_new_request(self) -> str:
        raw = (ROOT / "fixtures" / "mail" / "flow_normal.eml").read_bytes()
        raw = re.sub(rb"Message-ID: <[^>]*>", b"Message-ID: " + f"<live-{uuid4()}@test>".encode(), raw, count=1, flags=re.IGNORECASE)
        deps = UploadDependencies(lambda header: authenticate(header, url=URL, anon_key=setting("NEXT_PUBLIC_SUPABASE_ANON_KEY"), rest=self.rest),
                                  lambda: build_workflow_context(self.rest, ScriptedModel(NORMAL), "fake"), lambda: NOW)
        response = call(upload, deps, self.general, raw=raw)
        self.assertEqual(response.status, 200, response.body)
        return response.body["request"]["request_id"]

    def test_real_token_passes_and_a_bad_role_or_token_does_not(self):
        caller = authenticate(f"Bearer {self.general}", url=URL, anon_key=setting("NEXT_PUBLIC_SUPABASE_ANON_KEY"), rest=self.rest)
        self.assertEqual((caller.user_id, caller.role), (self.general_id, Role.GENERAL))
        admin = authenticate(f"Bearer {self.admin}", url=URL, anon_key=setting("NEXT_PUBLIC_SUPABASE_ANON_KEY"), rest=self.rest)
        self.assertEqual(admin.role, Role.ADMIN)
        upload_as_admin = UploadDependencies(lambda h: admin, lambda: None, lambda: NOW)
        self.assertEqual(call(upload, upload_as_admin, self.admin, raw=b"x").status, 403)

    def test_full_flow_approve_register_done_with_history_of_who_did_what(self):
        request_id = self.upload_new_request()
        decide_deps = decide_dependencies(setting)
        approved = call(decide, decide_deps, self.general, {"request_id": request_id, "action": "approve"})
        self.assertEqual((approved.status, approved.body["request"]["status"]), (200, "approved"), approved.body)

        catalog = load_catalog_from_db(self.rest)
        product = next(p for p in catalog.products if p.base_unit in p.units)
        payload = {"request_id": request_id, "customer_id": catalog.customers[0].id,
                   "header": {"po_number": "PO-LIVE", "ship_to": "서울", "desired_date": "2026-10-30", "currency": "KRW"},
                   "lines": [{"product_id": product.id, "quantity": "2", "unit": product.base_unit,
                              "unit_price": str(product.contract_price), "price_currency": "KRW"}]}
        register_deps = register_dependencies(setting)
        done = call(register, register_deps, self.general, payload)
        self.assertEqual((done.status, done.body["request"]["status"]), (200, "done"), done.body)
        self.assertEqual(done.body["order"]["items"][0]["base_quantity"], "2")
        again = call(register, register_deps, self.general, payload)
        self.assertEqual((again.status, again.body["order"]["order_id"]), (200, done.body["order"]["order_id"]))

        stored = self.rest.select("requests", select="status,approved_by", id=f"eq.{request_id}")[0]
        self.assertEqual((stored["status"], stored["approved_by"]), ("done", self.general_id))
        events = self.rest.select("request_events", request_id=f"eq.{request_id}", order="created_at.asc")
        self.assertEqual([(e["to_status"], e["actor_role"]) for e in events],
                         [("requested", "system"), ("approved", "general"), ("processing", "system"), ("done", "system")])
        self.assertEqual(events[1]["actor_id"], self.general_id)

    def test_db_itself_refuses_an_admin_token_even_if_the_code_layer_were_bypassed(self):
        request_id = self.upload_new_request()
        service = SupabaseRequestRepository(self.rest)
        current = service.get(request_id)
        result = transition(current, RequestStatus.APPROVED, actor=Actor(self.general_id, Role.GENERAL), at=NOW)
        as_admin = SupabaseRequestRepository(SupabaseRw(URL, setting("NEXT_PUBLIC_SUPABASE_ANON_KEY"), user_jwt=self.admin))
        with self.assertRaises(SupabaseError) as caught:
            as_admin.save_transition(current, result.request, result.entry)
        self.assertEqual(caught.exception.reason, "forbidden")
        self.assertEqual(service.get(request_id).status, RequestStatus.APPLIED)

    def test_another_general_user_cannot_see_decide_register_or_upload_the_same_mail(self):
        request_id = self.upload_new_request()
        decide_deps = decide_dependencies(setting)
        self.assertEqual(call(decide, decide_deps, self.other, {"request_id": request_id, "action": "approve"}).status, 404)
        self.assertEqual(call(register, register_dependencies(setting), self.other, {"request_id": request_id, "customer_id": "x", "header": {}, "lines": []}).status, 404)
        # 코드 층을 우회해도 DB가 막는다: 소유자가 아닌 일반 사용자의 토큰
        service = SupabaseRequestRepository(self.rest)
        current = service.get(request_id)
        result = transition(current, RequestStatus.APPROVED, actor=Actor(self.other_id, Role.GENERAL), at=NOW)
        as_other = SupabaseRequestRepository(SupabaseRw(URL, setting("NEXT_PUBLIC_SUPABASE_ANON_KEY"), user_jwt=self.other))
        with self.assertRaises(SupabaseError) as caught:
            as_other.save_transition(current, result.request, result.entry)
        self.assertEqual(caught.exception.reason, "forbidden")
        self.assertEqual(service.get(request_id).status, RequestStatus.APPLIED)
        self.assertEqual(service.get(request_id).owner_id, self.general_id)
        # 소유자가 아닌 사용자의 토큰으로는 요청 줄도 읽히지 않는다(RLS)
        as_other_rest = SupabaseRw(URL, setting("NEXT_PUBLIC_SUPABASE_ANON_KEY"), user_jwt=self.other)
        self.assertEqual(as_other_rest.select("requests", id=f"eq.{request_id}"), [])

    def test_reject_with_reason_and_no_token_is_401(self):
        request_id = self.upload_new_request()
        decide_deps = decide_dependencies(setting)
        rejected = call(decide, decide_deps, self.general, {"request_id": request_id, "action": "reject", "reason": "시험 반려"})
        self.assertEqual((rejected.status, rejected.body["request"]["status"]), (200, "rejected"), rejected.body)
        self.assertEqual(call(decide, decide_deps, "not-a-token", {"request_id": request_id, "action": "approve"}).status, 401)


if __name__ == "__main__":
    unittest.main()
