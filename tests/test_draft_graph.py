import unittest

from vibecoding_project.adapters.graphs.draft_graph import DraftGraph
from vibecoding_project.domain.chat import AgreementKind, DraftText, DraftTopic
from vibecoding_project.domain.chat_ports import ClassifierUnavailableError
from vibecoding_project.domain.draft_review import MAX_REWRITES

TOPIC = DraftTopic("가상식당", "양파", AgreementKind.UNIT_PRICE, "양파 단가 확인 메일 써줘")
GOOD = DraftText("[가상식당] 양파 단가 확인 요청드립니다",
                 "안녕하세요, 가상식당 담당자님.\n양파 단가와 관련해 확인이 필요한 점이 있어 문의드립니다. 현재 기준으로 합의된 내용이 맞는지 회신 부탁드립니다.\n감사합니다.")
BAD = DraftText("제목", "짧음")


class FakeComposer:
    """차례대로 초안을 돌려준다(마지막 것은 계속 돌려준다). 받은 피드백을 기록한다."""

    def __init__(self, *drafts, error=None):
        self.drafts, self.error, self.feedbacks = list(drafts), error, []

    def compose(self, topic, feedback):
        self.feedbacks.append(tuple(feedback))
        if self.error:
            raise self.error
        return self.drafts.pop(0) if len(self.drafts) > 1 else self.drafts[0]


class DraftGraphTest(unittest.TestCase):
    def test_a_good_first_draft_passes_review_without_rewriting(self):
        composer = FakeComposer(GOOD)
        outcome = DraftGraph(composer).run(TOPIC)
        self.assertEqual((outcome.draft, outcome.problems, outcome.attempts), (GOOD, (), 1))
        self.assertEqual(composer.feedbacks, [()])
        self.assertEqual([s.name for s in outcome.steps], ["compose", "review"])

    def test_a_bad_draft_is_rewritten_with_the_review_problems_as_feedback(self):
        composer = FakeComposer(BAD, GOOD)
        outcome = DraftGraph(composer).run(TOPIC)
        self.assertEqual((outcome.draft, outcome.problems, outcome.attempts), (GOOD, (), 2))
        self.assertEqual(composer.feedbacks[0], ())
        self.assertTrue(composer.feedbacks[1])  # 검토에서 나온 문제가 다음 작성에 전달된다
        self.assertEqual([s.name for s in outcome.steps], ["compose", "review", "compose", "review"])

    def test_it_stops_after_the_rewrite_limit_and_returns_the_problems(self):
        composer = FakeComposer(BAD)
        outcome = DraftGraph(composer).run(TOPIC)
        self.assertEqual(outcome.attempts, 1 + MAX_REWRITES)
        self.assertEqual(len(composer.feedbacks), 1 + MAX_REWRITES)
        self.assertTrue(outcome.problems)
        self.assertEqual(outcome.draft, BAD)

    def test_a_model_failure_is_not_hidden(self):
        with self.assertRaises(ClassifierUnavailableError):
            DraftGraph(FakeComposer(error=ClassifierUnavailableError("연결 실패"))).run(TOPIC)

    def test_allowed_numbers_are_passed_to_the_review(self):
        with_number = DraftText(GOOD.subject, GOOD.body.replace("현재 기준으로", "현재 1,400원으로"))
        self.assertEqual(DraftGraph(FakeComposer(with_number)).run(TOPIC, allowed_numbers=("1,400",)).problems, ())
        self.assertTrue(DraftGraph(FakeComposer(with_number)).run(TOPIC).problems)

    def test_the_trace_has_no_draft_text(self):
        outcome = DraftGraph(FakeComposer(GOOD)).run(TOPIC)
        joined = " ".join(s.summary for s in outcome.steps)
        self.assertNotIn("안녕하세요", joined)
        self.assertNotIn(GOOD.subject, joined)


if __name__ == "__main__":
    unittest.main()
