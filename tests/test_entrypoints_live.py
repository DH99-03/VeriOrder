import copy
import re
import unittest
from datetime import datetime, timezone
from uuid import uuid4

from tests.live_supabase import ROOT, URL, dev_client_rw, live_owner_id, skip_unless_live
from tests.test_workflow import NORMAL, ScriptedModel
from vibecoding_project.adapters.env_file import read_setting
from vibecoding_project.domain.roles import Role
from vibecoding_project.entrypoints.auth import AuthError, Caller, authenticate
from vibecoding_project.entrypoints.composition import build_workflow_context
from vibecoding_project.entrypoints.http import HttpRequest, dispatch
from vibecoding_project.entrypoints.upload import UploadDependencies, upload


@skip_unless_live
class LiveUploadTest(unittest.TestCase):
    """시험용 DB의 진짜 저장소로 접수 흐름을 돌린다(추출 모델만 가짜: 비용·비결정성을 피한다)."""

    def test_upload_saves_the_request_raw_extraction_and_returns_screen_data(self):
        rest = dev_client_rw()
        raw = (ROOT / "fixtures" / "mail" / "flow_normal.eml").read_bytes()
        unique = f"<live-{uuid4()}@test>".encode()
        raw = re.sub(rb"Message-ID: <[^>]*>", b"Message-ID: " + unique, raw, count=1, flags=re.IGNORECASE)
        data = copy.deepcopy(NORMAL)
        data["po_number"]["value"] = f"PO-{uuid4().hex[:8]}"  # 이전 시험이 남긴 같은 발주번호의 요청과 수정으로 판정되지 않게
        deps = UploadDependencies(lambda header: Caller(live_owner_id(), Role.GENERAL, "t"),
                                  lambda: build_workflow_context(rest, ScriptedModel(data), "fake"),
                                  lambda: datetime.now(timezone.utc))
        response = dispatch(lambda r: upload(r, deps), HttpRequest("POST", {"authorization": "Bearer t"}, raw, lambda n: None))
        self.assertEqual(response.status, 200, response.body)
        body = response.body
        self.assertEqual((body["request"]["status"], body["customer"]["status"], body["judgement"]["verdict"]),
                         ("requested", "matched", "new"))
        self.assertTrue(all(line["check"]["ok"] for line in body["order"]["lines"]), body["order"]["lines"])

        stored = rest.select("requests", select="status,ai_stage,mail_messages(raw_path)", id=f"eq.{body['request']['request_id']}")[0]
        self.assertEqual((stored["status"], stored["ai_stage"]), ("requested", "extracted"))
        self.assertEqual(rest.storage_download("mail-raw", stored["mail_messages"]["raw_path"]), raw)
        self.assertEqual(len(rest.select("extractions", request_id=f"eq.{body['request']['request_id']}")), 1)

    def test_bogus_token_is_refused_by_the_real_auth_server(self):
        anon = read_setting("NEXT_PUBLIC_SUPABASE_ANON_KEY", ROOT)
        if not anon:
            self.skipTest(".env에 NEXT_PUBLIC_SUPABASE_ANON_KEY가 없다")
        with self.assertRaises(AuthError) as caught:
            authenticate("Bearer not-a-real-token", url=URL, anon_key=anon, rest=dev_client_rw())
        self.assertEqual(caught.exception.status, 401)


if __name__ == "__main__":
    unittest.main()
