import base64
import hashlib
import hmac
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from vibecoding_project.adapters.gmail_source import API_URL, TOKEN_URL, GmailError, PostForm, post_form
from vibecoding_project.adapters.http_json import HttpGet, get_json

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
SCOPE = "https://www.googleapis.com/auth/gmail.readonly https://www.googleapis.com/auth/gmail.send"  # 읽기(받기)와 보내기만. 메일을 지우거나 고칠 수 없다
CALLBACK_PATH = "/api/gmail_connect_callback"
STATE_TTL = timedelta(minutes=10)
_STATE_LABEL = b"gmail-connect|"  # 같은 비밀을 다른 용도로 쓸 때 서명이 섞이지 않게 하는 이름표

Setting = Callable[[str], str | None]


@dataclass(frozen=True)
class OAuthClient:
    """구글 클라우드 콘솔의 '웹 애플리케이션' OAuth 클라이언트. 로컬에서 토큰을 받던 '데스크톱' 클라이언트와는 다르다."""

    client_id: str
    client_secret: str
    app_base_url: str  # 끝의 /는 뗀 배포 주소. 구글 콘솔의 '승인된 리디렉션 URI'는 redirect_uri와 글자까지 같아야 한다

    @property
    def redirect_uri(self) -> str:
        return self.app_base_url + CALLBACK_PATH

    @classmethod
    def from_setting(cls, setting: Setting) -> "OAuthClient":
        names = ("GOOGLE_OAUTH_CLIENT_ID", "GOOGLE_OAUTH_CLIENT_SECRET", "APP_BASE_URL")
        values = [setting(name) for name in names]
        if not all(values):
            raise GmailError("Gmail 연결 설정이 빠졌습니다. 환경변수 GOOGLE_OAUTH_CLIENT_ID, GOOGLE_OAUTH_CLIENT_SECRET, APP_BASE_URL을 확인해 주세요.")
        client_id, client_secret, base = values
        return cls(client_id, client_secret, base.rstrip("/"))  # type: ignore[union-attr]


@dataclass(frozen=True)
class Granted:
    access_token: str
    refresh_token: str


def sign_state(user_id: str, now: datetime, secret: str) -> str:
    """누가 연결을 시작했는지를 서명해 구글을 왕복시킨다. 서명이 없으면 남의 계정에 내 Gmail을 붙이는 요청을 만들 수 있다."""
    payload = f"{user_id}|{int((now + STATE_TTL).timestamp())}"
    return f"{_b64(payload.encode())}.{_signature(payload, secret)}"


def verify_state(state: str, now: datetime, secret: str) -> str:
    """서명과 유효 시간을 확인하고 연결을 시작한 user_id를 돌려준다."""
    invalid = GmailError("연결 요청이 올바르지 않거나 시간이 지났습니다. 연결 화면에서 다시 시도해 주세요.")
    encoded, _, signature = state.partition(".")
    try:
        payload = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)).decode()
        user_id, _, expires = payload.rpartition("|")
        expired = int(expires) < int(now.timestamp())
    except ValueError as error:  # 깨진 base64, 인코딩, 숫자
        raise invalid from error
    if not user_id or not hmac.compare_digest(signature, _signature(payload, secret)) or expired:
        raise invalid
    return user_id


def authorization_url(client: OAuthClient, state: str) -> str:
    """구글 동의 화면 주소. offline과 consent가 있어야 장기 열쇠(갱신 토큰)를 매번 받는다."""
    query = urllib.parse.urlencode({
        "client_id": client.client_id, "redirect_uri": client.redirect_uri, "response_type": "code", "scope": SCOPE,
        "access_type": "offline", "prompt": "consent", "state": state})
    return f"{AUTH_URL}?{query}"


def exchange_code(client: OAuthClient, code: str, *, post: PostForm = post_form) -> Granted:
    form = {"grant_type": "authorization_code", "code": code, "client_id": client.client_id,
            "client_secret": client.client_secret, "redirect_uri": client.redirect_uri}
    try:
        status, body = post(TOKEN_URL, form)
    except OSError as error:
        raise GmailError("구글 로그인 서버에 연결하지 못했습니다. 잠시 뒤 다시 시도해 주세요.") from error
    body = body if isinstance(body, dict) else {}
    if status != 200 or not body.get("access_token"):
        raise GmailError("구글이 연결을 승인하지 않았습니다. 연결 화면에서 다시 시도해 주세요.")
    if not body.get("refresh_token"):
        raise GmailError("구글이 장기 열쇠를 주지 않았습니다. 구글 계정의 '서드 파티 앱 연결'에서 이 앱을 지우고 다시 연결해 주세요.")
    return Granted(body["access_token"], body["refresh_token"])


def account_email(access_token: str, *, get: HttpGet = get_json) -> str:
    """연결한 Gmail 주소. gmail.readonly 권한으로 읽는다."""
    try:
        status, body = get(f"{API_URL}/profile", {"Authorization": f"Bearer {access_token}"})
    except OSError as error:
        raise GmailError("Gmail에 연결하지 못했습니다. 잠시 뒤 다시 시도해 주세요.") from error
    email = body.get("emailAddress") if isinstance(body, dict) else None
    if status != 200 or not email:
        raise GmailError("연결한 Gmail 주소를 확인하지 못했습니다. 연결 화면에서 다시 시도해 주세요.")
    return str(email)


def _signature(payload: str, secret: str) -> str:
    return hmac.new(secret.encode(), _STATE_LABEL + payload.encode(), hashlib.sha256).hexdigest()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")
