from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime

from vibecoding_project.adapters.gmail_oauth import (
    Granted,
    OAuthClient,
    account_email,
    authorization_url,
    exchange_code,
    sign_state,
    verify_state,
)
from vibecoding_project.adapters.gmail_source import GmailError
from vibecoding_project.adapters.supabase_rest import SupabaseError
from vibecoding_project.domain.roles import Role
from vibecoding_project.entrypoints.auth import Caller, require_role
from vibecoding_project.entrypoints.http import HttpError, HttpRequest, HttpResponse

CONNECT_SCREEN = "/settings/mail"  # S-11. 결과는 ?gmail=connected|denied|invalid|taken|failed 로 알려 화면이 한글 안내를 고른다


@dataclass(frozen=True)
class GmailConnectDependencies:
    authenticate: Callable[[str | None], Caller]
    client: OAuthClient
    state_secret: str
    now: Callable[[], datetime]
    save: Callable[[str, str, str], str]  # (profile_id, Gmail 주소, 열쇠) → 연결 id
    exchange: Callable[[OAuthClient, str], Granted] = exchange_code
    email_of: Callable[[str], str] = account_email
    taken_by: Callable[[str], str | None] = lambda email: None  # Gmail 주소 → 그 주소를 지금 연결해 둔 회원 id(없으면 None)


def start(request: HttpRequest, deps: GmailConnectDependencies) -> HttpResponse:
    """로그인한 일반 사용자에게 구글 동의 화면 주소를 준다. 화면이 그 주소로 이동시킨다(브라우저 이동은 로그인 토큰을 못 실어서 주소만 받는다)."""
    if request.method != "POST":
        raise HttpError(405, "허용하지 않는 방식입니다. 해결: POST로 요청해 주세요.")
    caller = deps.authenticate(request.headers.get("authorization"))
    require_role(caller, (Role.GENERAL,), "Gmail을 연결")
    state = sign_state(caller.user_id, deps.now(), deps.state_secret)
    return HttpResponse(200, {"url": authorization_url(deps.client, state)})


def finish(query: Mapping[str, str], deps: GmailConnectDependencies) -> str:
    """구글이 사용자를 돌려보낸 요청을 처리하고, 사용자를 보낼 화면 주소를 돌려준다. 원인 문구는 주소에 싣지 않는다."""
    return f"{deps.client.app_base_url}{CONNECT_SCREEN}?gmail={_outcome(query, deps)}"


def _outcome(query: Mapping[str, str], deps: GmailConnectDependencies) -> str:
    if query.get("error"):  # 사용자가 동의 화면에서 취소함
        return "denied"
    code, state = query.get("code"), query.get("state")
    if not code or not state:
        return "invalid"
    try:
        user_id = verify_state(state, deps.now(), deps.state_secret)
    except GmailError:
        return "invalid"
    try:
        granted = deps.exchange(deps.client, code)
        email = deps.email_of(granted.access_token)
        owner = deps.taken_by(email)
        if owner is not None and owner != user_id:  # 다른 계정이 이미 이 Gmail을 읽고 있다. 같은 계정이 다시 연결하는 것은 허용한다
            return "taken"
        deps.save(user_id, email, granted.refresh_token)
    except (GmailError, SupabaseError):
        return "failed"
    return "connected"
