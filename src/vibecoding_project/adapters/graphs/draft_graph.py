"""질문 메일 초안 그래프(LangGraph): 작성 → 검토 → (통과하지 못하면) 다시 작성 → 검토, 다시 쓰기는 최대 2번.

초안은 만들기만 한다. 승인 대기함에 올리는 일은 위층(ChatDraftService)이 하고 발송은 사람이 승인한 뒤에야 일어난다."""

import operator
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph

from vibecoding_project.adapters.graphs.trace import StepRecord, traced
from vibecoding_project.domain.chat import DraftText, DraftTopic
from vibecoding_project.domain.chat_ports import DraftComposer
from vibecoding_project.domain.draft_review import MAX_REWRITES, review_draft

_STEP_LIMIT = 20  # 작성·검토 최대 3번씩(6단계)보다 넉넉한 안전 상한


class DraftState(TypedDict, total=False):
    topic: DraftTopic
    allowed: tuple[str, ...]
    feedback: tuple[str, ...]
    draft: DraftText
    problems: tuple[str, ...]
    attempts: int
    steps: Annotated[list[StepRecord], operator.add]


@dataclass(frozen=True)
class DraftOutcome:
    draft: DraftText
    problems: tuple[str, ...]  # 끝내 고치지 못한 점(비어 있으면 검토 통과)
    attempts: int
    steps: tuple[StepRecord, ...]


class DraftGraph:
    def __init__(
        self,
        composer: DraftComposer,
        *,
        clock: Callable[[], float] = time.perf_counter,
        now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        self._app = _build(composer, clock, now)

    def run(self, topic: DraftTopic, allowed_numbers: Sequence[str] = ()) -> DraftOutcome:
        """모델을 쓸 수 없으면 ClassifierUnavailableError가 그대로 올라간다(초안을 지어내지 않는다)."""
        state = self._app.invoke({"topic": topic, "allowed": tuple(allowed_numbers), "feedback": (), "attempts": 0, "steps": []},
                                 {"recursion_limit": _STEP_LIMIT})
        return DraftOutcome(state["draft"], state["problems"], state["attempts"], tuple(state["steps"]))


def _build(composer: DraftComposer, clock, now_fn):
    def step(name: str, fn, summarize):
        return traced(name, fn, summarize, clock=clock, now=now_fn)

    def compose(state: DraftState) -> dict:
        return {"draft": composer.compose(state["topic"], state["feedback"]), "attempts": state["attempts"] + 1}

    def review(state: DraftState) -> dict:
        problems = review_draft(state["draft"], state["topic"], state["allowed"])
        return {"problems": problems, "feedback": problems}

    graph = StateGraph(DraftState)
    graph.add_node("compose", step("compose", compose, lambda u: f"attempt={u['attempts']}"))
    graph.add_node("review", step("review", review, lambda u: f"problems={len(u['problems'])}"))
    graph.add_edge(START, "compose")
    graph.add_edge("compose", "review")
    graph.add_conditional_edges("review", _after_review, {"compose": "compose", "done": END})
    return graph.compile()


def _after_review(state: DraftState) -> str:
    return "compose" if state["problems"] and state["attempts"] < 1 + MAX_REWRITES else "done"
