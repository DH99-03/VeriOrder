"""실제 DB 시험이 함께 쓰는 도우미: 시험 사용자의 이름으로 가상 메일을 접수해 (요청 id, 메일 id)를 돌려준다. 추출 모델만 가짜다."""
import copy
import re
from datetime import datetime, timezone
from uuid import uuid4

from tests.live_supabase import ROOT, URL
from tests.test_workflow import NORMAL, ScriptedModel
from vibecoding_project.adapters.env_file import read_setting
from vibecoding_project.entrypoints.auth import authenticate
from vibecoding_project.entrypoints.composition import build_workflow_context
from vibecoding_project.entrypoints.http import HttpRequest, dispatch
from vibecoding_project.entrypoints.upload import UploadDependencies, upload


def upload_flow_mail(rest, token: str) -> tuple[str, str]:
    raw = (ROOT / "fixtures" / "mail" / "flow_normal.eml").read_bytes()
    raw = re.sub(rb"Message-ID: <[^>]*>", b"Message-ID: " + f"<live-{uuid4()}@test>".encode(), raw, count=1, flags=re.IGNORECASE)
    data = copy.deepcopy(NORMAL)
    data["po_number"]["value"] = f"PO-{uuid4().hex[:8]}"  # 이전 시험의 같은 발주번호와 수정으로 판정되지 않게
    anon = read_setting("NEXT_PUBLIC_SUPABASE_ANON_KEY", ROOT)
    deps = UploadDependencies(lambda header: authenticate(header, url=URL, anon_key=anon, rest=rest),
                              lambda: build_workflow_context(rest, ScriptedModel(data), "fake"), lambda: datetime.now(timezone.utc))
    response = dispatch(lambda r: upload(r, deps), HttpRequest("POST", {"authorization": f"Bearer {token}"}, raw, lambda name: None))
    if response.status != 200:
        raise RuntimeError(f"시험 메일 접수에 실패했습니다(상태 {response.status}): {response.body}")
    request_id = response.body["request"]["request_id"]
    mail_id = rest.select("requests", select="mail_message_id", id=f"eq.{request_id}")[0]["mail_message_id"]
    return request_id, mail_id
