from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from vibecoding_project.adapters.supabase_rest import SupabaseError
from vibecoding_project.domain.request import RequestStatus
from vibecoding_project.domain.request_flow import ConcurrentChangeError, TransitionError, transition
from vibecoding_project.domain.request_repository import RequestRepository
from vibecoding_project.domain.roles import Actor, Role
from vibecoding_project.entrypoints.auth import Caller, require_role
from vibecoding_project.entrypoints.http import HttpError, HttpRequest, HttpResponse, json_body
from vibecoding_project.entrypoints.serialize import request_to_dict

_ACTIONS = {"approve": RequestStatus.APPROVED, "reject": RequestStatus.REJECTED}


@dataclass(frozen=True)
class DecideDependencies:
    authenticate: Callable[[str | None], Caller]
    read: RequestRepository  # 읽기는 서버 키로
    as_caller: Callable[[Caller], RequestRepository]  # 쓰기는 호출한 사람의 토큰으로 해서 DB가 그 사람의 역할로 판단하게 한다
    now: Callable[[], datetime]


def decide(request: HttpRequest, deps: DecideDependencies) -> HttpResponse:
    """요청을 승인하거나 반려한다(반려는 사유 필수). 일반 역할만. 코드가 한 번, DB 함수(transition_request)가 한 번 더 막는다."""
    if request.method != "POST":
        raise HttpError(405, "허용하지 않는 방식입니다. 해결: POST로 요청해 주세요.")
    caller = deps.authenticate(request.headers.get("authorization"))
    require_role(caller, (Role.GENERAL,), "승인·반려")
    body = json_body(request)
    request_id, action, reason = body.get("request_id"), body.get("action"), body.get("reason")
    if not isinstance(request_id, str) or action not in _ACTIONS:
        raise HttpError(400, "요청 값이 맞지 않습니다. 원인: request_id가 없거나 action이 approve·reject가 아닙니다. 해결: 확인 화면의 버튼이 보내는 값을 확인해 주세요.")
    if action == "reject" and not (isinstance(reason, str) and reason.strip()):
        raise HttpError(400, "반려할 수 없습니다. 원인: 반려 사유가 없습니다. 해결: 사유를 적어 주세요.")
    try:
        current = deps.read.get(request_id)
        if current.owner_id != caller.user_id:  # 서버 키로 읽으므로 소유자를 직접 확인한다(DB 트리거가 한 번 더 막는다)
            raise KeyError(request_id)
        result = transition(current, _ACTIONS[action], actor=Actor(caller.user_id, caller.role), at=deps.now(), reason=reason)
        deps.as_caller(caller).save_transition(current, result.request, result.entry)
    except KeyError as error:
        raise HttpError(404, f"요청 {request_id}을(를) 찾을 수 없습니다. 원인: 없는 요청입니다. 해결: 목록을 새로 고쳐 주세요.") from error
    except (TransitionError, ConcurrentChangeError) as error:
        raise HttpError(409, str(error)) from error
    except SupabaseError as error:
        if error.reason == "forbidden":
            raise HttpError(403, "DB가 이 계정의 변경을 거부했습니다. 원인: 역할 또는 요청 상태가 허용되지 않습니다. 해결: 일반(영업지원팀) 계정인지 확인해 주세요.") from error
        raise
    return HttpResponse(200, {"request": request_to_dict(result.request)})
