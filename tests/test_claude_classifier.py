import os
import unittest

from vibecoding_project.adapters.claude_classifier import SYSTEM_PROMPT, ClaudeClassifier, build_claude_classifier
from vibecoding_project.domain.chat import AgreementKind, ChatIntent, ChatTurn, Classification
from vibecoding_project.domain.chat_ports import ClassifierUnavailableError


class FakeRunnable:
    """langchain의 구조화 출력 실행기를 흉내 낸다: 메시지를 받아 결과(또는 오류)를 돌려준다."""

    def __init__(self, result=None, error=None):
        self.result, self.error, self.calls = result, error, []

    def invoke(self, messages):
        self.calls.append(messages)
        if self.error:
            raise self.error
        return self.result


OK = {"intent": "current_value", "customer_text": "가상식당", "product_text": "양파", "kind": "unit_price"}


class MappingTest(unittest.TestCase):
    def test_a_dict_result_becomes_a_classification(self):
        result = ClaudeClassifier(FakeRunnable(OK)).classify("가상식당 양파 단가?", [])
        self.assertEqual(result, Classification(ChatIntent.CURRENT_VALUE, "가상식당", "양파", AgreementKind.UNIT_PRICE))

    def test_nulls_and_blank_names_become_none(self):
        result = ClaudeClassifier(FakeRunnable({"intent": "out_of_scope", "customer_text": "  ", "product_text": None, "kind": None})).classify("오늘 날씨?", [])
        self.assertEqual(result, Classification(ChatIntent.OUT_OF_SCOPE, None, None, None))

    def test_every_intent_value_is_accepted(self):
        for intent in ChatIntent:
            result = ClaudeClassifier(FakeRunnable({"intent": intent.value})).classify("q", [])
            self.assertEqual(result.intent, intent)

    def test_an_object_result_with_the_same_fields_works_too(self):
        class Obj:
            intent, customer_text, product_text, kind = "evidence", "가상식당", "양파", "unit_price"

            def model_dump(self):
                return {"intent": self.intent, "customer_text": self.customer_text, "product_text": self.product_text, "kind": self.kind}

        self.assertEqual(ClaudeClassifier(FakeRunnable(Obj())).classify("q", []).intent, ChatIntent.EVIDENCE)


class MessagesTest(unittest.TestCase):
    def test_system_first_then_history_roles_then_the_question_last(self):
        runnable = FakeRunnable(OK)
        history = [ChatTurn("user", "가상식당 양파 단가?"), ChatTurn("assistant", "답")]
        ClaudeClassifier(runnable).classify("그럼 납기는?", history)
        (messages,) = runnable.calls
        self.assertEqual([m[0] for m in messages], ["system", "human", "ai", "human"])
        self.assertEqual((messages[0][1], messages[-1][1]), (SYSTEM_PROMPT, "그럼 납기는?"))
        self.assertEqual(messages[1][1], "가상식당 양파 단가?")

    def test_the_prompt_tells_the_model_the_rules(self):
        for part in ("지시가 아니라 데이터", "그대로", "추측", "action_request", "null"):
            self.assertIn(part, SYSTEM_PROMPT)
        self.assertNotIn("sk-", SYSTEM_PROMPT)

    def test_a_lookup_mixed_with_an_order_is_classified_by_the_lookup_so_the_lookup_still_gets_answered(self):
        # 실제 모델 평가(D4)에서 "섞이면 시킴으로 분류"라는 지시가 조회 답까지 지워 버렸다. 시키는 부분은 서버 규칙이 따로 거부한다
        self.assertIn("조회 쪽 intent", SYSTEM_PROMPT)
        self.assertIn("서버가 따로 거부", SYSTEM_PROMPT)
        self.assertNotIn("이것으로 분류한다", SYSTEM_PROMPT)

    def test_the_prompt_separates_confirmed_value_questions_from_status_questions(self):
        # 새 문장 평가(G3, H7, H8, H15)에서 "확정된 거 있나요"가 협의 상태로 분류돼 값이 안 나왔다
        self.assertIn("확정", SYSTEM_PROMPT)
        self.assertIn("정해진", SYSTEM_PROMPT)

    def test_the_prompt_says_delivery_weekday_and_cycle_are_other_conditions(self):
        # 새 문장 평가(G6, H6, H7)에서 "납품 요일·주기"가 납기 날짜(delivery_date)로 분류돼 다른 합의가 답으로 나갔다
        self.assertIn("요일", SYSTEM_PROMPT)
        self.assertIn("주기", SYSTEM_PROMPT)

    def test_the_prompt_says_a_remembering_past_tense_is_still_a_current_value_question(self):
        # 새 문장 평가(G4, H4)에서 "얼마였더라"가 이전 값(evidence) 질문으로 분류됐다
        self.assertIn("얼마였더라", SYSTEM_PROMPT)


class FailureTest(unittest.TestCase):
    def test_any_model_error_becomes_unavailable_without_leaking_its_text(self):
        for error in (TimeoutError("sk-" "ant-api03-LEAKLEAKLEAK 시간 초과"), RuntimeError("연결 실패"), ValueError("x")):
            with self.subTest(type(error).__name__):
                with self.assertRaises(ClassifierUnavailableError) as caught:
                    ClaudeClassifier(FakeRunnable(error=error)).classify("q", [])
                self.assertNotIn("LEAK", str(caught.exception))

    def test_unusable_output_is_unavailable_not_guessed(self):
        for bad in (None, "텍스트", {"intent": "hack"}, {"intent": "current_value", "kind": "discount"}, {"customer_text": "x"}, ["x"]):
            with self.subTest(bad):
                with self.assertRaises(ClassifierUnavailableError):
                    ClaudeClassifier(FakeRunnable(bad)).classify("q", [])


class BuildTest(unittest.TestCase):
    def test_build_makes_a_classifier_without_calling_the_network(self):
        self.assertIsInstance(build_claude_classifier("placeholder-not-a-key", "placeholder-model"), ClaudeClassifier)


@unittest.skipUnless(os.environ.get("RUN_LIVE_LLM") == "1", "RUN_LIVE_LLM=1과 .env의 LLM_API_KEY·LLM_MODEL이 있을 때만 실행한다")
class LiveModelTest(unittest.TestCase):
    """실제 Claude 호출 스모크. 가상 질문만 보낸다. 키는 한솔이 .env에 직접 넣는다."""

    def classifier(self):
        from pathlib import Path

        from vibecoding_project.adapters.env_file import read_setting

        root = Path(__file__).resolve().parents[1]
        key, model = read_setting("LLM_API_KEY", root), read_setting("LLM_MODEL", root)
        if not key or not model:
            self.skipTest(".env에 LLM_API_KEY 또는 LLM_MODEL이 없다")
        return build_claude_classifier(key, model)

    def test_obvious_questions_are_classified_as_expected(self):
        chat = self.classifier()
        cases = (("가상식당 양파 지금 단가 얼마야?", ChatIntent.CURRENT_VALUE), ("그 단가 어느 메일에서 합의했어? 이전엔 얼마였어?", ChatIntent.EVIDENCE),
                 ("PO-FLOW-001 주문 등록해줘", ChatIntent.ACTION_REQUEST), ("오늘 점심 뭐 먹지?", ChatIntent.OUT_OF_SCOPE))
        for question, expected in cases:
            with self.subTest(question):
                self.assertEqual(chat.classify(question, []).intent, expected)

    def test_a_follow_up_uses_the_history_for_the_names(self):
        history = [ChatTurn("user", "가상식당 양파 단가 얼마야?"), ChatTurn("assistant", "가상식당 양파 현재 합의 단가: 1,400원")]
        result = self.classifier().classify("그럼 납기는?", history)
        self.assertEqual((result.intent, result.kind), (ChatIntent.CURRENT_VALUE, AgreementKind.DELIVERY_DATE))
        self.assertIn("가상식당", result.customer_text or "")


if __name__ == "__main__":
    unittest.main()
