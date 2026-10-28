import unittest

from vibecoding_project.domain.chat import AgreementKind, DraftText, DraftTopic
from vibecoding_project.domain.draft_review import MAX_REWRITES, review_draft

TOPIC = DraftTopic("가상식당", "양파", AgreementKind.UNIT_PRICE, "양파 단가 확인 메일 써줘")
GOOD = DraftText("[가상식당] 양파 단가 확인 요청드립니다",
                 "안녕하세요, 가상식당 담당자님.\n양파 단가와 관련해 확인이 필요한 점이 있어 문의드립니다. 현재 기준으로 합의된 내용이 맞는지 회신 부탁드립니다.\n감사합니다.")


class ReviewTest(unittest.TestCase):
    def test_a_polite_question_without_numbers_has_no_problems(self):
        self.assertEqual(review_draft(GOOD, TOPIC), ())

    def test_each_rule_reports_its_own_problem(self):
        cases = {
            "제목 비어 있음": DraftText("  ", GOOD.body),
            "본문 짧음": DraftText(GOOD.subject, "안녕하세요 감사합니다"),
            "인사 없음": DraftText(GOOD.subject, "양파 단가와 관련해 확인이 필요한 점이 있어 문의드립니다. 현재 기준으로 합의된 내용이 맞는지 회신 부탁드립니다. 감사합니다."),
            "맺음 없음": DraftText(GOOD.subject, "안녕하세요, 가상식당 담당자님. 양파 단가와 관련해 확인이 필요한 점이 있어 문의드립니다. 회신 부탁드립니다."),
            "품목 언급 없음": DraftText(GOOD.subject, "안녕하세요, 가상식당 담당자님. 최근 합의된 내용이 맞는지 확인이 필요해 문의드립니다. 회신 부탁드립니다. 감사합니다."),
            "숫자": DraftText(GOOD.subject, GOOD.body.replace("현재 기준으로", "현재 1,400원으로")),
            "확정 표현": DraftText(GOOD.subject, GOOD.body.replace("확인이 필요한", "확정되었음을 알리는")),
            "링크": DraftText(GOOD.subject, GOOD.body + "\nhttp://example.com"),
            "너무 긺": DraftText(GOOD.subject, GOOD.body + "가" * 2000),
        }
        for name, draft in cases.items():
            with self.subTest(name):
                self.assertTrue(review_draft(draft, TOPIC), name)

    def test_numbers_that_the_caller_allows_are_fine_and_others_are_not(self):
        draft = DraftText(GOOD.subject, GOOD.body.replace("현재 기준으로", "현재 1,400원으로"))
        self.assertEqual(review_draft(draft, TOPIC, allowed_numbers=("1,400",)), ())
        self.assertTrue(review_draft(draft, TOPIC, allowed_numbers=("1,300",)))

    def test_the_rewrite_limit_is_two(self):
        self.assertEqual(MAX_REWRITES, 2)

    def test_a_topic_without_a_product_does_not_need_the_product_name(self):
        topic = DraftTopic("가상식당", None, AgreementKind.DELIVERY_DATE, "납기 확인 메일")
        draft = DraftText("[가상식당] 납기 확인 요청", "안녕하세요, 가상식당 담당자님.\n납기와 관련해 확인이 필요한 점이 있어 문의드립니다. 회신 부탁드립니다.\n감사합니다.")
        self.assertEqual(review_draft(draft, topic), ())


if __name__ == "__main__":
    unittest.main()
