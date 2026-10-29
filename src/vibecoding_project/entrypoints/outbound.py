from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from vibecoding_project.adapters.gmail_source import GmailError
from vibecoding_project.domain.outbound import (
    MailSender, OutboundError, OutboundKind, OutboundMail, OutboundStatus, approve, queue_draft, reject, send_approved)
from vibecoding_project.domain.outbound_repository import OutboundRepository
from vibecoding_project.domain.request_repository import RequestRepository
from vibecoding_project.domain.request_flow import ConcurrentChangeError
from vibecoding_project.domain.roles import Actor, Role
from vibecoding_project.entrypoints.auth import Caller, require_role
from vibecoding_project.entrypoints.http import HttpError, HttpRequest, HttpResponse, json_body

MAX_SUBJECT, MAX_BODY = 200, 5000


@dataclass(frozen=True)
class OutboundDependencies:
    authenticate: Callable[[str | None], Caller]
    repo: OutboundRepository  # 서버 키로 쓴다. 쓰기 전에 아래 두 확인(호출한 사람의 권한으로 읽기)을 먼저 통과해야 한다
    sender_address_of: Callable[[Caller, str], str | None]  # 본인 접수 건이면 그 메일의 발신 주소, 아니면 None
    owns_mail: Callable[[Caller, str], bool]  # 본인 접수 건에 딸린 메일인지
    now: Callable[[], datetime]
    new_id: Callable[[], str]
    # 실제 발송: 보내는 부품을 주면 "보내기"가 승인과 발송을 한 번에 한다. None이면(발송 스위치가 꺼짐) 지금처럼 상태만 "보내기 승인됨"으로 바꾼다.
    # Gmail 연결이 없는 등 보낼 수 없으면 GmailError를 던지고, 그러면 메일은 아무것도 바뀌지 않는다.
    sender_for: Callable[[Caller], MailSender | None] = lambda caller: None
    requests: RequestRepository | None = None  # 질문 메일을 보내면 접수 건의 AI 단계가 "보완 질문 대기"가 된다


def save_outbound(request: HttpRequest, deps: OutboundDependencies) -> HttpResponse:
    """챗봇이 보여 준 초안 또는 담당자가 직접 쓴 메일을 "저장"하면 보낼 메일함에 '보내기 전'으로 올린다. 발송하지 않는다. 일반 역할만."""
    caller = _caller(request, deps, "보낼 메일 저장")
    body = json_body(request)
    request_id = body.get("request_id")
    subject, text = _text(body.get("subject"), "제목", MAX_SUBJECT), _text(body.get("body"), "본문", MAX_BODY)
    if not isinstance(request_id, str) or not request_id:
        raise _bad("request_id가 없습니다", "초안을 만든 접수 건의 id를 보내 주세요")
    created_by = _created_by(body.get("created_by"), caller)
    address = deps.sender_address_of(caller, request_id)
    if address is None:
        raise HttpError(404, f"접수 건 {request_id}을(를) 찾을 수 없습니다. 원인: 없거나 내 접수 건이 아닙니다. 해결: 접수 건 화면에서 다시 요청해 주세요.")
    try:
        mail = queue_draft(deps.repo, request_id=request_id, kind=OutboundKind.QUESTION, to_address=address, subject=subject,
                           body=text, created_by=created_by, new_id=deps.new_id)
    except OutboundError as error:
        raise HttpError(400, str(error)) from error
    return HttpResponse(200, {"outbound": _dict(mail)})


def decide_outbound(request: HttpRequest, deps: OutboundDependencies) -> HttpResponse:
    """보낼 메일함에서 "보내기"(마지막으로 다듬은 제목·본문 반영) 또는 "보내지 않기"(사유 필수). 일반 역할만, 본인 메일만."""
    caller = _caller(request, deps, "보내기 결정")
    body = json_body(request)
    outbound_id, action, reason = body.get("outbound_id"), body.get("action"), body.get("reason")
    if not isinstance(outbound_id, str) or action not in ("send", "reject"):
        raise _bad("outbound_id가 없거나 action이 send·reject가 아닙니다", "보낼 메일함의 버튼이 보내는 값을 확인해 주세요")
    if action == "reject" and not (isinstance(reason, str) and reason.strip()):
        raise _bad("보내지 않는 사유가 없습니다", "사유를 적어 주세요")
    subject = _optional_text(body.get("subject"), "제목", MAX_SUBJECT)
    text = _optional_text(body.get("body"), "본문", MAX_BODY)
    if not deps.owns_mail(caller, outbound_id):  # 남의 메일인지 없는 메일인지 알리지 않는다
        raise HttpError(404, f"메일 {outbound_id}을(를) 찾을 수 없습니다. 원인: 없거나 내 접수 건의 메일이 아닙니다. 해결: 목록을 새로 고쳐 주세요.")
    actor = Actor(caller.user_id, caller.role)
    try:
        if action == "send":
            mail = _send(deps, caller, actor, outbound_id, subject, text)
        else:
            mail = reject(deps.repo, outbound_id, actor, deps.now(), reason)
    except KeyError as error:
        raise HttpError(404, f"메일 {outbound_id}을(를) 찾을 수 없습니다. 원인: 없는 메일입니다. 해결: 목록을 새로 고쳐 주세요.") from error
    except GmailError as error:  # 보낼 Gmail을 찾지 못함(연결 없음·설정 빠짐). 메일은 바뀌지 않았다
        raise HttpError(412, f"메일을 보낼 수 없습니다. 원인: {error} 해결: 설정의 메일 연결에서 Gmail을 연결한 뒤 다시 눌러 주세요.") from error
    except (OutboundError, ConcurrentChangeError) as error:
        raise HttpError(409, str(error)) from error
    return HttpResponse(200, {"outbound": _dict(mail)})


def _send(deps: OutboundDependencies, caller: Caller, actor: Actor, outbound_id: str, subject: str | None, text: str | None) -> OutboundMail:
    """"보내기": 보낼 부품을 **먼저** 확인하고(없으면 승인도 하지 않는다), 보내기 전 메일은 승인한 뒤, 승인됐거나 실패한 메일은 보내기만 다시 한다."""
    sender = deps.sender_for(caller)
    mail = deps.repo.get(outbound_id)
    if sender is None or mail.status is OutboundStatus.PENDING:
        mail = approve(deps.repo, outbound_id, actor, deps.now(), subject=subject, body=text)
    if sender is None:
        return mail
    assert deps.requests is not None, "발송을 켰으면 접수 건 저장소도 주어야 한다"
    return send_approved(deps.repo, deps.requests, outbound_id, sender=sender, at=deps.now())


def _caller(request: HttpRequest, deps: OutboundDependencies, action: str) -> Caller:
    if request.method != "POST":
        raise HttpError(405, "허용하지 않는 방식입니다. 해결: POST로 요청해 주세요.")
    caller = deps.authenticate(request.headers.get("authorization"))
    require_role(caller, (Role.GENERAL,), action)
    return caller


def _text(value, name: str, limit: int) -> str:
    if not isinstance(value, str) or not value.strip():
        raise _bad(f"{name}이(가) 비어 있거나 글자가 아닙니다", f"{name}을(를) 적어 주세요")
    if len(value) > limit:
        raise _bad(f"{name}이(가) {limit}자를 넘습니다", f"{limit}자 안으로 줄여 주세요")
    return value


def _created_by(value, caller: Caller) -> str:
    """누가 쓴 글인지. 챗봇 초안은 'chatbot', 담당자가 직접 쓴 메일은 그 담당자 id로 남긴다(DB created_by). 모르면 'chatbot'으로 둔다(AI 글이 사람 글로 보이지 않게)."""
    if value is None or value == "chatbot":
        return "chatbot"
    if value == "person":
        return caller.user_id
    raise _bad("created_by가 chatbot·person이 아닙니다", "초안 저장은 chatbot, 직접 쓴 메일은 person으로 보내 주세요")


def _optional_text(value, name: str, limit: int) -> str | None:
    return None if value is None else _text(value, name, limit)


def _bad(cause: str, hint: str) -> HttpError:
    return HttpError(400, f"요청 값이 맞지 않습니다. 원인: {cause}. 해결: {hint}.")


def _dict(mail: OutboundMail) -> dict:
    return {"id": mail.outbound_id, "request_id": mail.request_id, "status": mail.status.value, "subject": mail.subject,
            "reason": mail.reason if mail.status is OutboundStatus.FAILED else ""}
