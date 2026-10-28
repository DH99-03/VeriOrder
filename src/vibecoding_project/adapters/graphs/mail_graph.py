"""메일 처리 그래프(LangGraph): 접수 → 처리 → 매칭 → 검증 → 판정 → 검토 표시 → 초안 → 마무리.

각 노드는 handle_incoming_mail이 쓰는 도메인 함수를 그대로 부른다. 같은 입력이면 결과가 같아야 하고(동등성 시험),
다른 점은 단계마다 기록이 남는다는 것뿐이다. 이 그래프는 요청 상태를 승인으로 바꾸거나 주문을 만들거나 메일을 보내지 않는다."""

import operator
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph

from vibecoding_project.adapters.graphs.trace import StepRecord, traced
from vibecoding_project.domain.amendment import Verdict, judge_incoming
from vibecoding_project.domain.intake import IntakeResult, receive_mail
from vibecoding_project.domain.matching import identify_customer
from vibecoding_project.domain.pipeline import ProcessResult, process_mail
from vibecoding_project.domain.request import AiStage
from vibecoding_project.domain.validation import validate_lines
from vibecoding_project.domain.workflow import (
    WorkflowContext, WorkflowResult, match_products, queue_question_draft)

_STEP_LIMIT = 16  # 그래프에 반복이 없다. 실수로 반복이 생겨도 멈추게 하는 안전 상한


class MailState(TypedDict, total=False):
    raw: bytes
    now: datetime
    owner_id: str
    intake: IntakeResult
    processed: ProcessResult
    mail: Any
    customer: Any
    products: tuple
    checks: tuple
    judgement: Any
    flagged: bool
    draft: Any
    result: WorkflowResult
    steps: Annotated[list[StepRecord], operator.add]


@dataclass(frozen=True)
class MailGraphResult:
    result: WorkflowResult
    steps: tuple[StepRecord, ...]


class MailGraph:
    def __init__(
        self,
        ctx: WorkflowContext,
        *,
        clock: Callable[[], float] = time.perf_counter,
        now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        self._app = _build(ctx, clock, now)

    def handle(self, raw_eml: bytes, *, now: datetime, owner_id: str) -> MailGraphResult:
        """handle_incoming_mail과 같은 입력·같은 결과. 접수에서 일어난 오류(읽을 수 없는 메일, 다른 사용자의 메일)는 그대로 올라간다."""
        state = self._app.invoke({"raw": raw_eml, "now": now, "owner_id": owner_id, "steps": []}, {"recursion_limit": _STEP_LIMIT})
        return MailGraphResult(state["result"], tuple(state["steps"]))


def _build(ctx: WorkflowContext, clock, now_fn):
    def step(name: str, fn, summarize):
        return traced(name, fn, summarize, clock=clock, now=now_fn)

    def intake(state: MailState) -> dict:
        return {"intake": receive_mail(state["raw"], ctx.requests, now=state["now"], new_id=ctx.new_request_id,
                                       parse=ctx.parse, owner_id=state["owner_id"])}

    def process(state: MailState) -> dict:
        request = state["intake"].request
        processed = process_mail(request.request_id, ctx.requests, parse=ctx.parse, read_attachment=ctx.read_attachment,
                                 model=ctx.model, model_name=ctx.model_name, now=state["now"])
        return {"processed": processed, "mail": ctx.parse(request.raw_eml)}

    def match(state: MailState) -> dict:
        request, order = state["intake"].request, state["processed"].normalized
        return {"customer": identify_customer(request.sender_address, ctx.catalog.customers), "products": match_products(ctx, order)}

    def validate(state: MailState) -> dict:
        return {"checks": validate_lines(state["processed"].normalized, state["products"], ctx.settings, ctx.fx)}

    def judge(state: MailState) -> dict:
        request, processed = state["intake"].request, state["processed"]
        return {"judgement": judge_incoming(
            ctx.requests, ctx.orders, new_request=request, mail=state["mail"], new_order=processed.normalized,
            products=ctx.catalog.products, learned_aliases=ctx.learned_aliases)}

    def review(state: MailState) -> dict:
        # 검증·거래처 식별에서 걸린 것도 '확인 필요'다. 모두 통과해야만 extracted로 남는다
        flagged = state["customer"].status != "matched" or not all(check.ok for check in state["checks"])
        if flagged:
            ctx.requests.update_ai_stage(state["intake"].request.request_id, AiStage.NEEDS_REVIEW)
        return {"flagged": flagged}

    def draft(state: MailState) -> dict:
        if state["judgement"].verdict is not Verdict.NEW:
            return {"draft": None}
        return {"draft": queue_question_draft(ctx, state["intake"].request, state["mail"], state["customer"],
                                              state["processed"].normalized, state["checks"], state["products"])}

    def finalize(state: MailState) -> dict:
        intake_result = state["intake"]
        if "processed" not in state:  # 이미 처리된 메일의 재접수
            return {"result": WorkflowResult(intake_result.request, True, intake_result.notice, None, None, (), (), None, None, ())}
        request = ctx.requests.get(intake_result.request.request_id)
        return {"result": WorkflowResult(
            request, intake_result.duplicate, intake_result.notice, state["customer"], state["processed"].normalized,
            state["products"], state["checks"], state["judgement"], state["draft"], state["processed"].attachments)}

    graph = StateGraph(MailState)
    graph.add_node("intake", step("intake", intake, lambda u: _intake_summary(u["intake"])))
    graph.add_node("process", step("process", process, lambda u: f"lines={len(u['processed'].normalized.lines)} attachments={len(u['processed'].attachments)}"))
    graph.add_node("match", step("match", match, lambda u: f"customer={u['customer'].status}"))
    graph.add_node("validate", step("validate", validate, lambda u: f"issues={sum(len(c.issues) for c in u['checks'])}"))
    graph.add_node("judge", step("judge", judge, lambda u: f"verdict={u['judgement'].verdict.value}"))
    graph.add_node("review", step("review", review, lambda u: f"flagged={u['flagged']}"))
    graph.add_node("draft", step("draft", draft, lambda u: f"drafted={u['draft'] is not None}"))
    graph.add_node("finalize", step("finalize", finalize, lambda u: f"stage={u['result'].request.ai_stage.value}"))
    graph.add_edge(START, "intake")
    graph.add_conditional_edges("intake", _after_intake, {"process": "process", "finalize": "finalize"})
    for before, after in (("process", "match"), ("match", "validate"), ("validate", "judge"), ("judge", "review"),
                          ("review", "draft"), ("draft", "finalize")):
        graph.add_edge(before, after)
    graph.add_edge("finalize", END)
    return graph.compile()


def _after_intake(state: MailState) -> str:
    result = state["intake"]
    return "finalize" if result.duplicate and result.request.ai_stage is not AiStage.CLASSIFIED else "process"


def _intake_summary(result: IntakeResult) -> str:
    return f"duplicate={result.duplicate} stage={result.request.ai_stage.value}"
