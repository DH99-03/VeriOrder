import json
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from typing import Any

# (방식, 주소, 머리글, 본문) → (상태 코드, JSON 본문 또는 None)
Transport = Callable[[str, str, Mapping[str, str], bytes | None], tuple[int, Any]]


class SupabaseError(Exception):
    """DB가 거부했다. code는 PostgREST 오류 코드, message는 DB 함수가 쓴 '영문코드: 설명'이다. 키는 들어가지 않는다."""

    def __init__(self, http_status: int, code: str, message: str) -> None:
        super().__init__(f"{http_status} {code} {message}")
        self.http_status, self.code, self.message = http_status, code, message

    @property
    def reason(self) -> str:
        """'forbidden', 'invalid_transition' 같은 앞부분. 서버 코드가 한글 안내로 바꾸는 열쇠다."""
        return self.message.split(":", 1)[0]


def _send(method: str, url: str, headers: Mapping[str, str], body: bytes | None) -> tuple[int, Any]:
    request = urllib.request.Request(url, data=body, method=method, headers=dict(headers))
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as error:
        status, raw = error.code, error.read()
    try:
        return status, json.loads(raw) if raw else None
    except json.JSONDecodeError:
        return status, None


class SupabaseRest:
    """Supabase REST(PostgREST)와 DB 함수(RPC) 호출. 표준 라이브러리만 쓴다.

    서버 작업은 서버 키로, 사용자 대신 하는 일(승인, 챗봇 조회)은 user_jwt를 함께 넘겨 DB가 그 사용자의 역할로 판단하게 한다.
    """

    def __init__(self, url: str, api_key: str, *, user_jwt: str | None = None, transport: Transport = _send) -> None:
        self._base, self._send = url.rstrip("/") + "/rest/v1", transport
        self._headers = {"apikey": api_key, "Content-Type": "application/json"}
        if user_jwt:
            self._headers["Authorization"] = f"Bearer {user_jwt}"
        elif not api_key.startswith("sb_"):
            self._headers["Authorization"] = f"Bearer {api_key}"  # 옛 형식(JWT) 키는 Authorization도 필요하다. 새 형식은 apikey만 쓴다

    def select(self, table: str, **params: str) -> list[dict]:
        query = urllib.parse.urlencode(params)
        body = self._call("GET", f"{self._base}/{table}" + (f"?{query}" if query else ""))
        return body if isinstance(body, list) else []

    def rpc(self, name: str, args: Mapping[str, Any]) -> Any:
        return self._call("POST", f"{self._base}/rpc/{name}", json.dumps(args, ensure_ascii=False).encode("utf-8"))

    def _call(self, method: str, url: str, body: bytes | None = None) -> Any:
        status, data = self._send(method, url, self._headers, body)
        if status >= 400:
            info = data if isinstance(data, dict) else {}
            raise SupabaseError(status, str(info.get("code", "")), str(info.get("message", "DB 요청이 거부되었습니다")))
        return data
