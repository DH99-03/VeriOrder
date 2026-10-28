"""LangGraph가 이 프로젝트 환경에서 도는지 확인하는 스모크 시험(단계 A). 모델 없이 가짜 분류기로 돈다.

고정된 단계, 조건부 분기, 부분 갱신을 돌려주는 노드, 단계 수 상한이 동작하는지 본다. 단계 B~C에서 실제 그래프 시험이 생기면 정리한다."""
import unittest
from typing import TypedDict

from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph


class State(TypedDict, total=False):
    question: str
    intent: str
    answer: str


def fake_classify(state: State) -> dict:
    """질문 문자열 → 분류 결과를 고정한 표(가짜 분류기)."""
    table = {"단가 얼마야?": "current_value", "주문 등록해줘": "action_request"}
    return {"intent": table.get(state["question"], "unclear")}


def route(state: State) -> str:
    return "refuse" if state["intent"] == "action_request" else "answer"


def build():
    graph = StateGraph(State)
    graph.add_node("classify", fake_classify)
    graph.add_node("answer", lambda s: {"answer": "조회 결과"})
    graph.add_node("refuse", lambda s: {"answer": "거부"})
    graph.add_edge(START, "classify")
    graph.add_conditional_edges("classify", route, {"answer": "answer", "refuse": "refuse"})
    graph.add_edge("answer", END)
    graph.add_edge("refuse", END)
    return graph.compile()


class GraphSmokeTest(unittest.TestCase):
    def test_conditional_edge_picks_the_branch_from_the_classification(self):
        app = build()
        self.assertEqual(app.invoke({"question": "단가 얼마야?"})["answer"], "조회 결과")
        self.assertEqual(app.invoke({"question": "주문 등록해줘"})["answer"], "거부")

    def test_unknown_question_goes_to_the_answer_branch_with_an_unclear_intent(self):
        result = build().invoke({"question": "???"})
        self.assertEqual((result["intent"], result["answer"]), ("unclear", "조회 결과"))

    def test_a_loop_is_stopped_by_the_step_limit(self):
        loop = StateGraph(State)
        loop.add_node("again", lambda s: {"answer": "x"})
        loop.add_edge(START, "again")
        loop.add_edge("again", "again")
        with self.assertRaises(GraphRecursionError):
            loop.compile().invoke({"question": "q"}, {"recursion_limit": 5})


if __name__ == "__main__":
    unittest.main()
