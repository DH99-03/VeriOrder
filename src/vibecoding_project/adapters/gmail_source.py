import base64
import json
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from vibecoding_project.adapters.http_json import USER_AGENT, HttpGet, get_json

TOKEN_URL = "https://oauth2.googleapis.com/token"
API_URL = "https://gmail.googleapis.com/gmail/v1/users/me"

# (주소, 양식 값) → (상태 코드, JSON 본문 또는 None). 연결 자체가 안 되면 OSError가 그대로 올라간다.
PostForm = Callable[[str, Mapping[str, str]], tuple[int, Any]]


class GmailError(Exception):
    """화면과 로그에 그대로 보여도 되는 한국어 문장만 담는다. 키, 토큰, 주소는 넣지 않는다."""


class GmailAuthError(GmailError):
    """구글이 열쇠(갱신 토큰)나 권한을 거부했다. 연결이 만료되었거나 사용자가 연결을 끊은 경우라 다시 연결해야 한다."""


@dataclass(frozen=True)
class GmailCredentials:
    client_id: str
    client_secret: str
    refresh_token: str

    @classmethod
    def from_setting(cls, setting: Callable[[str], str | None]) -> "GmailCredentials":
        values = [setting(name) for name in ("GMAIL_CLIENT_ID", "GMAIL_CLIENT_SECRET", "GMAIL_REFRESH_TOKEN")]
        if not all(values):
            raise GmailError("Gmail 연결 정보가 설정되지 않았습니다. 환경변수 GMAIL_CLIENT_ID, GMAIL_CLIENT_SECRET, GMAIL_REFRESH_TOKEN을 확인해 주세요.")
        return cls(*values)  # type: ignore[arg-type]


@dataclass(frozen=True)
class MessageRef:
    gmail_id: str
    message_id: str  # 메일 헤더 Message-ID에서 '<'와 '>'를 뗀 형태. 접수 건의 키와 같다


def post_form(url: str, form: Mapping[str, str], timeout: float = 20) -> tuple[int, Any]:
    request = urllib.request.Request(
        url, data=urllib.parse.urlencode(form).encode(), method="POST",
        headers={"User-Agent": USER_AGENT, "Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, None  # 오류 본문에 요청 값이 되돌아올 수 있어 읽지 않는다
    try:
        return status, json.loads(raw)
    except json.JSONDecodeError:
        return status, None


class GmailSource:
    """Gmail REST로 받은편지함의 최근 메일을 읽는다(F14a). 읽기 권한(gmail.readonly)만 쓴다."""

    def __init__(self, credentials: GmailCredentials, *, http_get: HttpGet = get_json, post: PostForm = post_form) -> None:
        self._credentials, self._get, self._post = credentials, http_get, post
        self._token: str | None = None

    def recent_refs(self, limit: int = 25, query: str = "in:inbox newer_than:2d") -> list[MessageRef]:
        """최근 메일의 Message-ID만 가볍게 읽는다(본문은 아직 받지 않는다). Message-ID가 없는 메일은 건너뛴다."""
        listing = self._call("/messages", q=query, maxResults=str(limit))
        refs = []
        for item in listing.get("messages", []):
            meta = self._call(f"/messages/{item['id']}", format="metadata", metadataHeaders="Message-ID")
            headers = {h.get("name", "").lower(): h.get("value", "") for h in meta.get("payload", {}).get("headers", [])}
            message_id = headers.get("message-id", "").strip().strip("<>")
            if message_id:
                refs.append(MessageRef(item["id"], message_id))
        return refs

    def fetch_raw(self, gmail_id: str) -> bytes:
        raw = self._call(f"/messages/{gmail_id}", format="raw").get("raw")
        if not isinstance(raw, str) or not raw:
            raise GmailError("Gmail이 메일 원문을 주지 않았습니다.")
        return base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))

    def _call(self, path: str, **params: str) -> dict[str, Any]:
        url = f"{API_URL}{path}?{urllib.parse.urlencode(params)}"
        try:
            status, body = self._get(url, {"Authorization": f"Bearer {self._access_token()}"})
        except OSError as error:
            raise GmailError("Gmail에 연결하지 못했습니다. 잠시 뒤 다시 시도해 주세요.") from error
        if status in (401, 403):
            raise GmailAuthError("Gmail이 접근을 거부했습니다. 연결 권한을 확인하고 갱신 토큰을 새로 받아 주세요.")
        if status != 200 or not isinstance(body, dict):
            raise GmailError(f"Gmail 응답을 읽지 못했습니다(상태 {status}).")
        return body

    def _access_token(self) -> str:
        if self._token is None:
            form = {"grant_type": "refresh_token", "client_id": self._credentials.client_id,
                    "client_secret": self._credentials.client_secret, "refresh_token": self._credentials.refresh_token}
            try:
                status, body = self._post(TOKEN_URL, form)
            except OSError as error:
                raise GmailError("구글 로그인 서버에 연결하지 못했습니다. 잠시 뒤 다시 시도해 주세요.") from error
            token = body.get("access_token") if isinstance(body, dict) else None
            if status in (400, 401):  # 구글이 열쇠를 거부한 경우만 만료로 본다. 5xx 같은 일시 오류는 연결을 끊지 않는다
                raise GmailAuthError("갱신 토큰이 만료되었거나 거부되었습니다. 로컬에서 다시 로그인해 토큰을 새로 받아 주세요.")
            if status != 200 or not token:
                raise GmailError(f"구글 로그인 서버가 열쇠를 확인하지 못했습니다(상태 {status}). 잠시 뒤 다시 시도해 주세요.")
            self._token = token
        return self._token
