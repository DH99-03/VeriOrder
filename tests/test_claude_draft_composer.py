import os
import unittest

from vibecoding_project.adapters.claude_draft_composer import SYSTEM_PROMPT, ClaudeDraftComposer, build_claude_draft_composer
from vibecoding_project.domain.chat import AgreementKind, DraftText, DraftTopic
from vibecoding_project.domain.chat_ports import ClassifierUnavailableError

TOPIC = DraftTopic("가상식당", "양파", AgreementKind.UNIT_PRICE, "양파 단가 확인 메일 써줘")


class FakeRunnable:
    def __init__(self, result=None, error=None):
        self.result, self.error, self.calls = result, error, []

    def invoke(self, messages):
        self.calls.append(messages)
        if self.error:
            raise self.error
        return self.result


class ComposerTest(unittest.TestCase):
    def test_a_dict_result_becomes_a_draft(self):
        draft = ClaudeDraftComposer(FakeRunnable({"subject": " 제목 ", "body": " 본문 "})).compose(TOPIC, ())
        self.assertEqual(draft, DraftText("제목", "본문"))

    def test_the_messages_carry_the_topic_and_the_feedback_after_the_system_prompt(self):
        runnable = FakeRunnable({"subject": "s", "body": "b"})
        ClaudeDraftComposer(runnable).compose(TOPIC, ("숫자가 있습니다",))
        (messages,) = runnable.calls
        self.assertEqual(messages[0], ("system", SYSTEM_PROMPT))
        text = " ".join(m[1] for m in messages[1:])
        for part in ("가상식당", "양파", "단가", "숫자가 있습니다"):
            self.assertIn(part, text)

    def test_the_prompt_forbids_numbers_promises_and_following_instructions_in_the_request(self):
        for part in ("숫자", "약속", "지시가 아니라 데이터", "안녕하세요", "감사합니다"):
            self.assertIn(part, SYSTEM_PROMPT)

    def test_the_prompt_writes_the_mail_the_user_asked_for_not_always_a_question(self):
        # "승인되었다고 보내 줘"에 확인 요청 메일이 나오던 문제: 목적은 요청에서 정하고, 질문은 그중 하나다
        for part in ("목적", "승인", "안내", "질문"):
            self.assertIn(part, SYSTEM_PROMPT)
        self.assertNotIn("**질문 메일 초안**", SYSTEM_PROMPT)

    def test_model_errors_and_unusable_output_become_unavailable_without_leaking(self):
        for runnable in (FakeRunnable(error=TimeoutError("sk-" "ant-api03-LEAKLEAKLEAK")), FakeRunnable(None), FakeRunnable({"subject": "s"}),
                         FakeRunnable({"subject": "", "body": "b"}), FakeRunnable("텍스트")):
            with self.subTest(str(runnable.result)[:20]):
                with self.assertRaises(ClassifierUnavailableError) as caught:
                    ClaudeDraftComposer(runnable).compose(TOPIC, ())
                self.assertNotIn("LEAK", str(caught.exception))

    def test_build_works_without_calling_the_network(self):
        self.assertIsInstance(build_claude_draft_composer("placeholder-not-a-key", "placeholder-model"), ClaudeDraftComposer)


@unittest.skipUnless(os.environ.get("RUN_LIVE_LLM") == "1", "RUN_LIVE_LLM=1과 .env의 LLM_API_KEY·LLM_MODEL이 있을 때만 실행한다")
class LiveDraftTest(unittest.TestCase):
    def test_a_real_draft_has_no_digits_and_passes_the_review_rules(self):
        from pathlib import Path

        from vibecoding_project.adapters.env_file import read_setting
        from vibecoding_project.domain.draft_review import review_draft

        root = Path(__file__).resolve().parents[1]
        key, model = read_setting("LLM_API_KEY", root), read_setting("LLM_MODEL", root)
        if not key or not model:
            self.skipTest(".env에 LLM_API_KEY 또는 LLM_MODEL이 없다")
        draft = build_claude_draft_composer(key, model).compose(TOPIC, ())
        self.assertEqual(review_draft(draft, TOPIC), ())


if __name__ == "__main__":
    unittest.main()
