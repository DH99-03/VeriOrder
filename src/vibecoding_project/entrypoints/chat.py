from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from vibecoding_project.domain.chat import ChatInputError, ChatTurn
from vibecoding_project.domain.roles import Role
from vibecoding_project.entrypoints.auth import Caller, require_role
from vibecoding_project.entrypoints.http import HttpError, HttpRequest, HttpResponse, json_body

if TYPE_CHECKING:  # 실행할 때는 불러오지 않는다: 그래프 라이브러리 import가 빠른 거절(401·400)을 느리게 만들지 않게
    from vibecoding_project.adapters.graphs.chat_graph import ChatGraph

MAX_HISTORY_ITEMS = 40  # 요청에 실을 수 있는 대화 메시지 수. 그래프는 이 중 최근 6쌍만 쓴다


@dataclass(frozen=True)
class ChatDependencies:
    authenticate: Callable[[str | None], Caller]
    graph_for: Callable[[Caller], "ChatGraph"]  # 그 사용자의 토큰으로 읽는 그래프를 요청마다 만든다
    test_data: bool = False  # 가상 자료로 시험 중이면 답에 "시험 자료" 표시(FR-513)


def chat(request: HttpRequest, deps: ChatDependencies) -> HttpResponse:
    """질문 하나에 저장된 합의 값과 근거로 답한다. 일반 역할만. 등록·발송·수정·저장 호출은 이 길에 없다(읽기 전용)."""
    if request.method != "POST":
        raise HttpError(405, "허용하지 않는 방식입니다. 해결: POST로 질문을 보내 주세요.")
    caller = deps.authenticate(request.headers.get("authorization"))
    require_role(caller, (Role.GENERAL,), "챗봇을 사용")
    body = json_body(request)
    question, history, request_id = body.get("question"), _history(body.get("history")), body.get("request_id")
    if not isinstance(question, str):
        raise HttpError(400, "요청 값이 맞지 않습니다. 원인: question이 글자가 아닙니다. 해결: 질문을 글자로 보내 주세요.")
    if request_id is not None and not isinstance(request_id, str):
        raise HttpError(400, "요청 값이 맞지 않습니다. 원인: request_id가 글자가 아닙니다. 해결: 챗봇을 연 접수 건의 id를 보내 주세요.")
    try:
        result = deps.graph_for(caller).ask(question, history, request_id=request_id)
    except ChatInputError as error:
        raise HttpError(400, str(error)) from error
    answer = result.answer
    if result.model_unavailable and not answer.refused:
        raise HttpError(503, answer.text)  # 분류 모델을 쓸 수 없다. 저장된 값은 바뀌지 않았다
    return HttpResponse(200, {
        "answer": answer.text, "intent": answer.intent.value, "refused": answer.refused,
        "sources": [{"kind": s.kind, "id": s.id, "request_id": s.request_id, "label": s.label} for s in answer.sources],
        "clarification": answer.clarification, "test_data": deps.test_data,
        "draft": None if answer.draft is None else {"request_id": answer.draft.request_id, "subject": answer.draft.subject,
                                                     "body": answer.draft.body, "problems": list(answer.draft.problems)},
    })


def _history(raw) -> tuple[ChatTurn, ...]:
    if raw is None:
        return ()
    problem = "history가 {role, text} 목록이 아닙니다"
    if not isinstance(raw, list) or len(raw) > MAX_HISTORY_ITEMS:
        raise _bad(f"history가 목록이 아니거나 {MAX_HISTORY_ITEMS}개를 넘습니다")
    turns = []
    for item in raw:
        if not isinstance(item, dict) or not isinstance(item.get("role"), str) or not isinstance(item.get("text"), str):
            raise _bad(problem)
        turns.append(ChatTurn(item["role"], item["text"]))
    return tuple(turns)


def _bad(cause: str) -> HttpError:
    return HttpError(400, f"요청 값이 맞지 않습니다. 원인: {cause}. 해결: 최근 대화를 {{role, text}} 목록으로 {MAX_HISTORY_ITEMS}개 이하로 보내 주세요.")
