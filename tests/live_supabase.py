"""실제 DB에 겨루는 시험의 공통 준비. RUN_LIVE_SUPABASE=1일 때만 돌고, 시험용 프로젝트가 아니면 거부한다."""
import os
import unittest
from pathlib import Path

from vibecoding_project.adapters.env_file import read_setting
from vibecoding_project.adapters.supabase_rest import SupabaseRest
from vibecoding_project.adapters.supabase_rw import SupabaseRw

DEV_REF = "yamanitwmqjxfoekgaxn"  # order-mail-dev. 팀 DB(VeriOrder)에는 시험 자료를 쓰지 않는다
ROOT = Path(__file__).resolve().parents[1]

LIVE = os.environ.get("RUN_LIVE_SUPABASE") == "1"
URL = read_setting("NEXT_PUBLIC_SUPABASE_URL", ROOT) if LIVE else None
KEY = read_setting("SUPABASE_SERVICE_ROLE_KEY", ROOT) if LIVE else None

skip_unless_live = unittest.skipUnless(LIVE and URL and KEY, "RUN_LIVE_SUPABASE=1과 .env의 URL·서버 키가 있을 때만 실행한다")


def _guard() -> None:
    if DEV_REF not in (URL or ""):
        raise RuntimeError(f"시험용 프로젝트({DEV_REF})가 아닌 DB입니다. .env의 NEXT_PUBLIC_SUPABASE_URL을 확인해 주세요.")


def dev_client() -> SupabaseRest:
    _guard()
    return SupabaseRest(URL, KEY)


def dev_client_rw() -> SupabaseRw:
    _guard()
    return SupabaseRw(URL, KEY)


def ensure_login(email: str, role: str) -> tuple[str, str]:
    """시험용 프로젝트에 시험 사용자(가짜 주소)를 만들거나 비밀번호를 새로 정하고 로그인해 (사용자 id, 토큰)을 돌려준다.

    비밀번호는 실행마다 무작위로 만들어 화면·파일·로그에 남기지 않는다. 사용자는 승인 기록(approved_by)이 참조해 지울 수 없어 계속 쓴다."""
    import json
    import secrets
    import urllib.error
    import urllib.request

    _guard()
    anon = read_setting("NEXT_PUBLIC_SUPABASE_ANON_KEY", ROOT)
    password = secrets.token_urlsafe(24)

    def call(method: str, path: str, key: str, body: dict | None = None):
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(f"{URL}{path}", data=data, method=method,
                                         headers={"apikey": key, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return response.status, json.loads(response.read() or b"null")
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read() or b"null")

    status, user = call("POST", "/auth/v1/admin/users", KEY, {"email": email, "password": password, "email_confirm": True})
    if status >= 400:  # 이미 있으면 찾아서 비밀번호만 바꾼다
        _, listing = call("GET", "/auth/v1/admin/users?per_page=200", KEY)
        user = next(u for u in listing["users"] if u["email"] == email)
        call("PUT", f"/auth/v1/admin/users/{user['id']}", KEY, {"password": password})
    user_id = user["id"]
    dev_client_rw().patch("profiles", {"role": role}, id=f"eq.{user_id}")
    status, session = call("POST", "/auth/v1/token?grant_type=password", anon, {"email": email, "password": password})
    if status != 200:
        raise RuntimeError(f"시험 사용자 로그인에 실패했습니다(상태 {status}).")
    return user_id, session["access_token"]


_OWNER: list[str] = []


def live_owner_id() -> str:
    """시험이 직접 넣는 요청의 담당자(owner_id). 시험용 일반 사용자 한 명을 한 번만 만든다."""
    if not _OWNER:
        _OWNER.append(ensure_login("live-test-general@example.com", "general")[0])
    return _OWNER[0]
