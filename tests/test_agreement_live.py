import copy
import json
import re
import unittest
from datetime import datetime, timezone
from uuid import uuid4

from tests.live_supabase import ROOT, URL, dev_client_rw, ensure_login, skip_unless_live
from tests.test_workflow import NORMAL, ScriptedModel
from vibecoding_project.adapters.env_file import read_setting
from vibecoding_project.adapters.supabase_catalog import load_catalog_from_db
from vibecoding_project.adapters.supabase_rest import SupabaseError
from vibecoding_project.adapters.supabase_rw import SupabaseRw
from vibecoding_project.entrypoints.agreement import save_agreement
from vibecoding_project.entrypoints.auth import authenticate
from vibecoding_project.entrypoints.composition import agreement_dependencies, build_workflow_context
from vibecoding_project.entrypoints.http import HttpRequest, dispatch
from vibecoding_project.entrypoints.upload import UploadDependencies, upload


def setting(name):
    return read_setting(name, ROOT)


def call(handler, deps, token, payload):
    return dispatch(lambda r: handler(r, deps), HttpRequest("POST", {"authorization": f"Bearer {token}"}, json.dumps(payload).encode(), setting))


@skip_unless_live
class LiveAgreementTest(unittest.TestCase):
    """시험용 DB에서 시험 사용자 토큰으로 합의를 저장하고, 바뀌면 이전 값이 대체됨으로 남는지 본다. 합의 줄은 지울 수 없어 남는다."""

    @classmethod
    def setUpClass(cls):
        cls.rest = dev_client_rw()
        cls.general_id, cls.general = ensure_login("live-test-general@example.com", "general")
        cls.admin_id, cls.admin = ensure_login("live-test-admin@example.com", "admin")
        cls.other_id, cls.other = ensure_login("live-test-general2@example.com", "general")
        catalog = load_catalog_from_db(cls.rest)
        cls.customer, cls.product = catalog.customers[0].id, catalog.products[0].id

    def upload_mail(self, token) -> tuple[str, str]:
        raw = (ROOT / "fixtures" / "mail" / "flow_normal.eml").read_bytes()
        raw = re.sub(rb"Message-ID: <[^>]*>", b"Message-ID: " + f"<live-{uuid4()}@test>".encode(), raw, count=1, flags=re.IGNORECASE)
        data = copy.deepcopy(NORMAL)
        data["po_number"]["value"] = f"PO-{uuid4().hex[:8]}"
        deps = UploadDependencies(lambda header: authenticate(header, url=URL, anon_key=setting("NEXT_PUBLIC_SUPABASE_ANON_KEY"), rest=self.rest),
                                  lambda: build_workflow_context(self.rest, ScriptedModel(data), "fake"), lambda: datetime.now(timezone.utc))
        response = dispatch(lambda r: upload(r, deps), HttpRequest("POST", {"authorization": f"Bearer {token}"}, raw, setting))
        self.assertEqual(response.status, 200, response.body)
        request_id = response.body["request"]["request_id"]
        mail_id = self.rest.select("requests", select="mail_message_id", id=f"eq.{request_id}")[0]["mail_message_id"]
        return request_id, mail_id

    def payload(self, mail_id, request_id, value):
        return {"customer_id": self.customer, "product_id": self.product, "kind": "unit_price", "value_number": value, "unit": "kg",
                "currency": "KRW", "summary": f"시험 합의 {value}원", "effective_from": "2026-11-01", "source_mail_id": mail_id,
                "request_id": request_id, "evidence": {"source": "S2", "location": "본문 2문장"}}

    def test_saving_twice_keeps_the_old_value_as_superseded_and_only_one_is_current(self):
        request_id, mail_id = self.upload_mail(self.general)
        deps = agreement_dependencies(setting)
        first = call(save_agreement, deps, self.general, self.payload(mail_id, request_id, "1300"))
        self.assertEqual((first.status, first.body["agreement"]["state"], first.body["agreement"]["value_number"]), (200, "current", "1300"), first.body)
        second = call(save_agreement, deps, self.general, self.payload(mail_id, request_id, "1400"))
        self.assertEqual((second.status, second.body["agreement"]["value_number"]), (200, "1400"), second.body)
        rows = self.rest.select("agreements", customer_id=f"eq.{self.customer}", product_id=f"eq.{self.product}", kind="eq.unit_price",
                                recorded_by=f"eq.{self.general_id}", order="created_at.asc")
        by_id = {r["id"]: r for r in rows}
        self.assertEqual(by_id[first.body["agreement"]["id"]]["state"], "superseded")
        self.assertEqual(by_id[first.body["agreement"]["id"]]["superseded_by"], second.body["agreement"]["id"])
        self.assertEqual([r["value_number"] for r in rows if r["state"] == "current"].count(1400), 1)
        self.assertEqual(len([r for r in rows if r["state"] == "current"]), 1)  # 유효한 줄은 하나뿐
        self.assertEqual(by_id[second.body["agreement"]["id"]]["recorded_by"], self.general_id)

    def test_another_users_mail_cannot_be_a_source_and_the_admin_cannot_save(self):
        request_id, mail_id = self.upload_mail(self.general)
        deps = agreement_dependencies(setting)
        other = call(save_agreement, deps, self.other, self.payload(mail_id, request_id, "1500"))
        self.assertEqual(other.status, 404, other.body)  # 남의 메일은 보이지 않는다
        self.assertEqual(call(save_agreement, deps, self.admin, self.payload(mail_id, request_id, "1500")).status, 403)
        self.assertEqual(call(save_agreement, deps, "not-a-token", self.payload(mail_id, request_id, "1500")).status, 401)

    def test_db_refuses_an_admin_token_even_if_the_code_layer_were_bypassed(self):
        request_id, mail_id = self.upload_mail(self.general)
        as_admin = SupabaseRw(URL, setting("NEXT_PUBLIC_SUPABASE_ANON_KEY"), user_jwt=self.admin)
        args = {k: v for k, v in {
            "p_customer_id": self.customer, "p_product_id": self.product, "p_kind": "unit_price", "p_value_number": "1500",
            "p_value_date": None, "p_unit": "kg", "p_currency": "KRW", "p_summary": "우회 시험", "p_effective_from": None,
            "p_source_mail_id": mail_id, "p_request_id": request_id, "p_evidence": {}}.items()}
        with self.assertRaises(SupabaseError) as caught:
            as_admin.rpc("record_agreement", args)
        self.assertEqual(caught.exception.reason, "forbidden")

    def test_the_service_key_cannot_rewrite_a_saved_agreement(self):
        request_id, mail_id = self.upload_mail(self.general)
        saved = call(save_agreement, agreement_dependencies(setting), self.general, self.payload(mail_id, request_id, "1600"))
        with self.assertRaises(SupabaseError):
            self.rest.patch("agreements", {"value_number": "1"}, id=f"eq.{saved.body['agreement']['id']}")
        with self.assertRaises(SupabaseError):
            self.rest.delete("agreements", id=f"eq.{saved.body['agreement']['id']}")


if __name__ == "__main__":
    unittest.main()
