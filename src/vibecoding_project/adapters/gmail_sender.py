import base64
import json
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from email.message import EmailMessage
from typing import Any

from vibecoding_project.adapters.gmail_source import API_URL, TOKEN_URL, GmailCredentials, PostForm, post_form
from vibecoding_project.adapters.http_json import USER_AGENT
from vibecoding_project.domain.outbound import MailSendError

# (주소, 머리글, JSON 본문) → (상태 코드, JSON 본문 또는 None). 연결 자체가 안 되면 OSError가 그대로 올라간다.
PostJson = Callable[[str, Mapping[str, str], Mapping[str, Any]], tuple[int, Any]]

_RESERVED_SUFFIXES = (".example", ".test", ".invalid", ".localhost", ".example.com", ".example.org", ".example.net")
_RESERVED_DOMAINS = ("example", "localhost", "example.com", "example.org", "example.net")

RECONNECT = "설정의 메일 연결에서 Gmail을 다시 연결해(메일 보내기 권한을 허용) 주세요."


def post_json(url: str, headers: Mapping[str, str], payload: Mapping[str, Any], timeout: float = 20) -> tuple[int, Any]:
    request = urllib.request.Request(
        url, data=json.dumps(payload).encode(), method="POST",
        headers={"User-Agent": USER_AGENT, "Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, None  # 오류 본문에 요청 값이 되돌아올 수 있어 읽지 않는다
    try:
        return status, json.loads(raw)
    except json.JSONDecodeError:
        return status, None


def is_reserved_address(address: str) -> bool:
    """예시·시험용으로 예약된 도메인(.example 등)은 받을 수 없는 주소라 보내면 반송만 된다."""
    domain = address.rsplit("@", 1)[-1].strip().lower()
    return domain in _RESERVED_DOMAINS or domain.endswith(_RESERVED_SUFFIXES)


class GmailSender:
    """MailSender의 Gmail 구현. 연결한 사용자의 Gmail 계정으로 메일 한 통을 보낸다(gmail.send 권한).

    받는 사람은 호출하는 쪽이 정하며, 이 부품은 주소를 바꾸거나 더하지 않는다. 오류 문구에는 키·토큰·주소를 넣지 않는다."""

    def __init__(self, credentials: GmailCredentials, from_address: str, *, post_form: PostForm = post_form,
                 post_json: PostJson = post_json) -> None:
        self._credentials, self._from, self._post_form, self._post_json = credentials, from_address, post_form, post_json
        self._token: str | None = None

    def send(self, to_address: str, subject: str, body: str) -> None:
        if is_reserved_address(to_address):
            raise MailSendError("받는 주소가 예시용 도메인(.example 등)이라 실제로 보낼 수 없어요. 실제로 받을 수 있는 주소의 메일로 시험해 주세요.")
        raw = self._raw(to_address, subject, body)
        try:
            status, _ = self._post_json(f"{API_URL}/messages/send", {"Authorization": f"Bearer {self._access_token()}"}, {"raw": raw})
        except OSError as error:
            raise MailSendError("Gmail에 연결하지 못했습니다. 잠시 뒤 다시 시도해 주세요.") from error
        if status in (401, 403):
            raise MailSendError(f"Gmail이 메일 보내기를 거부했습니다. {RECONNECT}")
        if status != 200:
            raise MailSendError(f"Gmail이 메일을 받아들이지 않았습니다(상태 {status}). 잠시 뒤 다시 시도해 주세요.")

    def _raw(self, to_address: str, subject: str, body: str) -> str:
        message = EmailMessage()
        try:
            message["To"], message["From"], message["Subject"] = to_address, self._from, subject
        except ValueError as error:  # 줄바꿈이 든 머리글(다른 받는 사람을 몰래 끼우는 수법)
            raise MailSendError("제목이나 받는 주소에 줄바꿈이 있어 보낼 수 없어요. 줄바꿈을 지워 주세요.") from error
        message.set_content(body)
        return base64.urlsafe_b64encode(message.as_bytes()).decode()

    def _access_token(self) -> str:
        if self._token is None:
            form = {"grant_type": "refresh_token", "client_id": self._credentials.client_id,
                    "client_secret": self._credentials.client_secret, "refresh_token": self._credentials.refresh_token}
            try:
                status, body = self._post_form(TOKEN_URL, form)
            except OSError as error:
                raise MailSendError("구글 로그인 서버에 연결하지 못했습니다. 잠시 뒤 다시 시도해 주세요.") from error
            token = body.get("access_token") if isinstance(body, dict) else None
            if status in (400, 401):  # 구글이 열쇠를 거부한 경우만 다시 연결을 안내한다. 5xx 같은 일시 오류는 아니다
                raise MailSendError(f"구글이 Gmail 연결 열쇠를 거부했습니다. {RECONNECT}")
            if status != 200 or not token:
                raise MailSendError(f"구글 로그인 서버가 열쇠를 확인하지 못했습니다(상태 {status}). 잠시 뒤 다시 시도해 주세요.")
            self._token = token
        return self._token
