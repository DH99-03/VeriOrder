from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from vibecoding_project.adapters.eml_parser import MailParseError
from vibecoding_project.domain.intake import ForeignMailError
from vibecoding_project.domain.mail_triage import MailRejected
from vibecoding_project.domain.roles import Role
from vibecoding_project.domain.workflow import WorkflowContext, WorkflowResult, handle_incoming_mail
from vibecoding_project.entrypoints.auth import Caller, require_role
from vibecoding_project.entrypoints.http import HttpError, HttpRequest, HttpResponse
from vibecoding_project.entrypoints.serialize import workflow_result_to_dict

MAX_BODY = 4_000_000  # Vercel 함수 요청 본문 한도(4.5MB)보다 작게


def direct_handle(ctx: WorkflowContext, raw: bytes, now: datetime, owner_id: str) -> tuple[WorkflowResult, tuple]:
    """기존의 직선 흐름. 단계 기록은 없다(빈 튜플)."""
    return handle_incoming_mail(ctx, raw, now=now, owner_id=owner_id), ()


@dataclass(frozen=True)
class UploadDependencies:
    authenticate: Callable[[str | None], Caller]
    context: Callable[[], WorkflowContext]
    now: Callable[[], datetime]
    handle: Callable[[WorkflowContext, bytes, datetime, str], tuple[WorkflowResult, tuple]] = direct_handle  # 단계형 그래프로 바꿀 수 있다


def upload(request: HttpRequest, deps: UploadDependencies) -> HttpResponse:
    """.eml 원문(본문 그대로)을 받아 접수부터 질문 초안(승인 대기)까지 하고 확인 화면 값을 돌려준다. 일반 역할만."""
    if request.method != "POST":
        raise HttpError(405, "허용하지 않는 방식입니다. 해결: POST로 .eml 원문을 보내 주세요.")
    caller = deps.authenticate(request.headers.get("authorization"))
    require_role(caller, (Role.GENERAL,), "메일을 업로드")
    if not request.body:
        raise HttpError(400, "업로드할 메일이 비어 있습니다. 원인: 요청 본문에 .eml 내용이 없습니다. 해결: .eml 파일을 골라 다시 올려 주세요.")
    if len(request.body) > MAX_BODY:
        raise HttpError(413, "메일이 너무 큽니다. 원인: 본문과 첨부가 4MB를 넘습니다. 해결: 첨부를 줄이거나 나눠 올려 주세요.")
    try:
        result, steps = deps.handle(deps.context(), request.body, deps.now(), caller.user_id)
    except MailParseError as error:
        raise HttpError(422, str(error)) from error
    except ForeignMailError as error:
        raise HttpError(409, str(error)) from error
    except MailRejected as error:
        raise HttpError(422, str(error)) from error
    body = workflow_result_to_dict(result)
    if steps:  # 단계형 흐름일 때만: 단계 이름·시각·소요·요약(키·원문 없음)
        body["trace"] = [step.as_dict() for step in steps]
    return HttpResponse(200, body)
