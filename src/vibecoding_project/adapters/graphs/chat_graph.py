"""챗봇 그래프(LangGraph). 분류 → 해석 → 조회 → 마무리의 고정된 단계이고 모델은 분류에만 쓴다.

숫자는 저장된 합의 값에서만 나오고(domain/chat_rules), 이 그래프에는 쓰는 호출이 없다(AgreementReader는 읽기만).
모델 호출은 질문당 한 번이고 그래프에는 반복이 없다."""

import operator
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph

from vibecoding_project.adapters.graphs.trace import StepRecord, traced
from vibecoding_project.domain.catalog import Catalog
from vibecoding_project.domain.chat import ChatAnswer, ChatIntent, ChatTurn, Classification
from vibecoding_project.domain.chat_ports import AgreementReader, ClassifierUnavailableError, DraftService, QuestionClassifier
from vibecoding_project.domain.chat_rules import (
    GENERIC_CLARIFY_TEXT, Resolution, answer_clarify, answer_current, answer_draft, answer_draft_needs_request,
    answer_draft_request_not_found, answer_evidence, answer_not_found,
    answer_out_of_scope, answer_refusal, answer_unavailable, answer_unsupported, check_question, has_action_request,
    resolve_draft, resolve_entities, screen_for, trim_history)

_LOOKUP_INTENTS = (ChatIntent.CURRENT_VALUE, ChatIntent.EVIDENCE)
_STEP_LIMIT = 12  # 그래프에 반복이 없어 닿을 일이 없지만, 실수로 반복이 생겨도 멈추게 하는 안전 상한


class ChatState(TypedDict, total=False):
    question: str
    request_id: str | None  # 초안 요청이 올릴 접수 건(챗봇 패널을 연 화면이 알려 준다)
    history: tuple[ChatTurn, ...]
    mixed_action: bool  # 질문에 시킴 표현이 있다(분류와 상관없이 거부)
    classification: Classification | None
    model_unavailable: bool  # 분류 모델을 쓸 수 없었다(서버 함수가 503으로 알린다)
    resolution: Resolution
    answer: ChatAnswer
    steps: Annotated[list[StepRecord], operator.add]


@dataclass(frozen=True)
class ChatResult:
    answer: ChatAnswer
    steps: tuple[StepRecord, ...]
    model_unavailable: bool = False


class ChatGraph:
    def __init__(
        self,
        classifier: QuestionClassifier,
        reader: AgreementReader,
        catalog: Catalog,
        learned_aliases: Mapping[str, str] | None = None,
        *,
        drafts: DraftService | None = None,
        sender_of: Callable[[str], str | None] | None = None,
        latest_request_of: Callable[[tuple[str, ...]], str | None] | None = None,
        clock: Callable[[], float] = time.perf_counter,
        now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        """sender_of: 접수 건 id → 그 메일의 보낸 주소(사용자 권한으로 읽음). 질문에 거래처가 없을 때 그 주소를 거래처로 쓴다.
        latest_request_of: 거래처 발신 주소들 → 그 주소에서 온 가장 최근 접수 건 id. 접수 건 화면 밖에서 초안을 요청할 때 쓴다."""
        self._app = _build(_with_request_sender(classifier, sender_of), reader, catalog, learned_aliases or {},
                           clock, now, drafts, latest_request_of)

    def ask(self, question: str, history: Sequence[ChatTurn] = (), request_id: str | None = None) -> ChatResult:
        """입력 점검에 걸리면 모델을 부르기 전에 ChatInputError. 그 밖에는 항상 답을 돌려준다."""
        checked = check_question(question)
        result = self._app.invoke(
            {"question": checked, "request_id": request_id, "history": trim_history(history), "mixed_action": has_action_request(checked), "steps": []},
            {"recursion_limit": _STEP_LIMIT},
        )
        return ChatResult(result["answer"], tuple(result["steps"]), result.get("model_unavailable", False))


def _with_request_sender(classifier, sender_of):
    """분류 결과에 거래처가 없고 챗봇을 접수 건 화면에서 열었으면, 그 메일의 보낸 주소를 거래처 글자로 채운다."""
    def classify(question, history, request_id):
        result = classifier.classify(question, history)
        if sender_of is None or not request_id or (result.customer_text or "").strip():
            return result
        sender = sender_of(request_id)
        return replace(result, customer_text=sender) if sender else result
    return classify


def _build(classify_for_request, reader, catalog, aliases, clock, now, drafts, latest_request_of=None):
    def step(name: str, fn, summarize):
        return traced(name, fn, summarize, clock=clock, now=now)

    def classify(state: ChatState) -> dict:
        try:
            return {"classification": classify_for_request(state["question"], state["history"], state.get("request_id"))}
        except ClassifierUnavailableError:
            # 모델 없이도 할 수 있는 안전한 답만: 시킴이면 거부, 아니면 안내 문장
            return {"classification": None, "model_unavailable": True,
                    "answer": answer_refusal() if state["mixed_action"] else answer_unavailable()}

    def static(state: ChatState) -> dict:
        intent = state["classification"].intent
        if intent is ChatIntent.ACTION_REQUEST:
            return {"answer": answer_refusal()}
        if intent is ChatIntent.OUT_OF_SCOPE:
            return {"answer": answer_out_of_scope(state["question"])}
        if intent in (ChatIntent.STATUS, ChatIntent.DRAFT_REQUEST):
            return {"answer": answer_unsupported(intent, state["question"])}
        if screen_for(state["question"]) is not None:  # unclear로 분류돼도 화면 정보를 묻는 말이면 되묻지 않고 화면을 알려 준다
            return {"answer": answer_out_of_scope(state["question"])}
        return {"answer": answer_clarify(GENERIC_CLARIFY_TEXT)}

    def resolve(state: ChatState) -> dict:
        resolution = resolve_entities(state["classification"], catalog, aliases)
        if resolution.status == "clarify":
            return {"resolution": resolution, "answer": answer_clarify(resolution.message)}
        if resolution.status == "not_found":
            return {"resolution": resolution, "answer": answer_not_found(state["classification"].intent)}
        return {"resolution": resolution}

    def lookup(state: ChatState) -> dict:
        resolution, intent = state["resolution"], state["classification"].intent
        args = (resolution.customer.id, resolution.product.id if resolution.product else None, resolution.kind)
        current = reader.current(*args)
        if current is None:
            return {"answer": answer_not_found(intent)}
        if intent is ChatIntent.EVIDENCE:
            return {"answer": answer_evidence(resolution, current, reader.superseded(*args))}
        return {"answer": answer_current(resolution, current)}

    def draft(state: ChatState) -> dict:
        resolution = resolve_draft(state["classification"], catalog, aliases, state["question"])
        if resolution.status == "clarify":
            return {"answer": answer_clarify(resolution.message)}
        if resolution.status == "not_found":
            return {"answer": answer_not_found(ChatIntent.DRAFT_REQUEST)}
        request_id = state.get("request_id") or _latest_request(resolution.topic.customer_name)
        if not request_id:
            return {"answer": answer_draft_needs_request()}
        try:
            result = drafts.create(request_id, resolution.topic)
        except KeyError:
            return {"answer": answer_draft_request_not_found()}
        except ClassifierUnavailableError:
            return {"model_unavailable": True, "answer": answer_unavailable()}
        return {"answer": answer_draft(result)}

    def _latest_request(customer_name: str) -> str | None:
        # 승인 뒤 다른 화면에서 "승인됐다고 메일 써줘"처럼 요청해도, 그 거래처에서 받은 가장 최근 메일을 초안의 접수 건으로 쓴다
        customer = next((c for c in catalog.customers if c.name == customer_name), None)
        if latest_request_of is None or customer is None or not customer.sender_addresses:
            return None
        return latest_request_of(customer.sender_addresses)

    def after_classify(state: ChatState) -> str:
        if "answer" in state:  # 모델을 쓸 수 없어 이미 답이 정해졌다
            return "finalize"
        intent = state["classification"].intent
        if intent is ChatIntent.DRAFT_REQUEST and drafts is not None:
            return "draft"
        return "resolve" if intent in _LOOKUP_INTENTS else "static"

    def finalize(state: ChatState) -> dict:
        answer = state["answer"]
        if state["mixed_action"] and not answer.refused:
            answer = answer_refusal(answer)  # 조회는 답하고 시킨 것은 거부한다
        return {"answer": answer}

    graph = StateGraph(ChatState)
    graph.add_node("classify", step("classify", classify, _classify_summary))
    graph.add_node("static", step("static", static, lambda u: f"intent={u['answer'].intent.value}"))
    graph.add_node("resolve", step("resolve", resolve, lambda u: f"status={u['resolution'].status}"))
    graph.add_node("lookup", step("lookup", lookup, lambda u: f"found={bool(u['answer'].sources)}"))
    graph.add_node("draft", step("draft", draft, lambda u: f"intent={u['answer'].intent.value} sources={len(u['answer'].sources)}"))
    graph.add_node("finalize", step("finalize", finalize, lambda u: f"refused={u['answer'].refused}"))
    graph.add_edge(START, "classify")
    graph.add_conditional_edges("classify", after_classify, {"resolve": "resolve", "static": "static", "draft": "draft", "finalize": "finalize"})
    graph.add_edge("draft", "finalize")
    graph.add_edge("static", "finalize")
    graph.add_conditional_edges("resolve", lambda s: "finalize" if "answer" in s else "lookup", {"lookup": "lookup", "finalize": "finalize"})
    graph.add_edge("lookup", "finalize")
    graph.add_edge("finalize", END)
    return graph.compile()


def _classify_summary(update: Mapping[str, Any]) -> str:
    classification = update.get("classification")
    return "unavailable" if classification is None else f"intent={classification.intent.value}"
