import copy
import re
import unittest
from datetime import datetime, timezone
from uuid import uuid4

from tests.live_supabase import ROOT, URL, dev_client_rw, ensure_login, skip_unless_live
from tests.test_upload_graph import graph_handle
from tests.test_workflow import NORMAL, ScriptedModel
from vibecoding_project.adapters.env_file import read_setting
from vibecoding_project.entrypoints.auth import authenticate
from vibecoding_project.entrypoints.composition import build_workflow_context
from vibecoding_project.entrypoints.http import HttpRequest, dispatch
from vibecoding_project.entrypoints.upload import UploadDependencies, direct_handle, upload


@skip_unless_live
class LiveMailGraphTest(unittest.TestCase):
    """시험용 DB의 진짜 저장소로 단계형 그래프와 기존 흐름을 각각 돌려 같은 저장 결과가 나오는지 본다(추출 모델만 가짜)."""

    def run_upload(self, rest, token, handle):
        raw = (ROOT / "fixtures" / "mail" / "flow_normal.eml").read_bytes()
        raw = re.sub(rb"Message-ID: <[^>]*>", b"Message-ID: " + f"<live-{uuid4()}@test>".encode(), raw, count=1, flags=re.IGNORECASE)
        data = copy.deepcopy(NORMAL)
        data["po_number"]["value"] = f"PO-{uuid4().hex[:8]}"
        anon = read_setting("NEXT_PUBLIC_SUPABASE_ANON_KEY", ROOT)
        deps = UploadDependencies(lambda header: authenticate(header, url=URL, anon_key=anon, rest=rest),
                                  lambda: build_workflow_context(rest, ScriptedModel(data), "fake"), lambda: datetime.now(timezone.utc), handle)
        response = dispatch(lambda r: upload(r, deps), HttpRequest("POST", {"authorization": f"Bearer {token}"}, raw, lambda n: None))
        self.assertEqual(response.status, 200, response.body)
        return response.body

    def test_graph_and_direct_flow_leave_the_same_kind_of_saved_state(self):
        rest = dev_client_rw()
        _, token = ensure_login("live-test-general@example.com", "general")
        results = {}
        for name, handle in (("direct", direct_handle), ("graph", graph_handle)):
            body = self.run_upload(rest, token, handle)
            request_id = body["request"]["request_id"]
            stored = rest.select("requests", select="status,ai_stage", id=f"eq.{request_id}")[0]
            extractions = rest.select("extractions", select="status", request_id=f"eq.{request_id}")
            results[name] = (body["request"]["status"], body["request"]["ai_stage"], body["judgement"]["verdict"], body["customer"]["status"],
                             [line["check"]["ok"] for line in body["order"]["lines"]], stored["ai_stage"], [e["status"] for e in extractions])
            self.assertEqual(("trace" in body), name == "graph")
        self.assertEqual(results["direct"], results["graph"])


if __name__ == "__main__":
    unittest.main()
