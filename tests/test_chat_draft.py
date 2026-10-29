import unittest

from tests.test_chat_graph import CATALOG, CUSTOMER, ONION, PRICE, FakeClassifier, classification, fact
from vibecoding_project.adapters.graphs.chat_graph import ChatGraph
from vibecoding_project.adapters.memory_agreement_reader import MemoryAgreementReader
from vibecoding_project.domain.chat import ChatIntent, Classification, DraftResult, DraftTopic
from vibecoding_project.domain.chat_ports import ClassifierUnavailableError

ASK = f"{CUSTOMER.name}에 {ONION.name} 단가 확인 메일 초안 써줘"


def draft_classification(**changes):
    values = {"intent": ChatIntent.DRAFT_REQUEST, "customer": CUSTOMER.name, "product": ONION.name, "kind": PRICE} | changes
    return classification(**values)


class FakeDrafts:
    def __init__(self, problems=(), error=None):
        self.problems, self.error, self.calls = problems, error, []

    def create(self, request_id, topic):
        self.calls.append((request_id, topic))
        if self.error:
            raise self.error
        return DraftResult(request_id, "[가상식당] 단가 확인 요청드립니다", "단가를 확인해 주세요.", tuple(self.problems))


def graph(drafts, table=None, error=None, facts=()):
    classifier = FakeClassifier(table if table is not None else {ASK: draft_classification()}, error=error)
    return ChatGraph(classifier, MemoryAgreementReader(list(facts)), CATALOG, drafts=drafts), classifier


class DraftRequestTest(unittest.TestCase):
    def test_the_draft_is_shown_in_the_answer_and_nothing_is_saved_or_sent(self):
        drafts = FakeDrafts()
        chat, _ = graph(drafts)
        result = chat.ask(ASK, request_id="r-1")
        answer = result.answer
        self.assertEqual(answer.intent, ChatIntent.DRAFT_REQUEST)
        self.assertIn("저장", answer.text)
        self.assertIn("보낼 메일함", answer.text)
        self.assertEqual((answer.draft.request_id, answer.draft.subject, answer.draft.body), ("r-1", "[가상식당] 단가 확인 요청드립니다", "단가를 확인해 주세요."))
        self.assertNotIn("검토에서 확인이 필요한 점", answer.text)
        self.assertFalse(answer.refused)
        self.assertEqual(answer.sources, ())
        self.assertEqual(drafts.calls, [("r-1", DraftTopic(CUSTOMER.name, ONION.name, PRICE, ASK))])
        self.assertEqual([s.name for s in result.steps], ["classify", "draft", "finalize"])

    def test_review_problems_that_remain_are_shown_in_the_answer_not_in_the_draft(self):
        chat, _ = graph(FakeDrafts(problems=("숫자 '1,400'는 쓸 수 없습니다",)))
        result = chat.ask(ASK, request_id="r-1")
        text = result.answer.text
        self.assertIn("검토에서 확인이 필요한 점", text)
        self.assertIn("숫자", text)
        self.assertNotIn("숫자", result.answer.draft.body)

    def test_without_a_request_it_asks_back_and_creates_nothing(self):
        drafts = FakeDrafts()
        chat, _ = graph(drafts)
        answer = chat.ask(ASK).answer
        self.assertIn("접수 건", answer.clarification)
        self.assertEqual(drafts.calls, [])

    def test_outside_a_request_screen_it_uses_the_latest_mail_from_that_customer(self):
        drafts, asked = FakeDrafts(), []
        chat = ChatGraph(FakeClassifier({ASK: draft_classification()}), MemoryAgreementReader([]), CATALOG, drafts=drafts,
                         latest_request_of=lambda addresses: asked.append(addresses) or "r-latest")
        answer = chat.ask(ASK).answer  # 승인 뒤 다른 화면에서 "승인났다고 메일 써줘"
        self.assertEqual(answer.draft.request_id, "r-latest")
        self.assertEqual(asked, [CUSTOMER.sender_addresses])

    def test_if_no_mail_from_that_customer_is_found_it_still_asks_back(self):
        drafts = FakeDrafts()
        chat = ChatGraph(FakeClassifier({ASK: draft_classification()}), MemoryAgreementReader([]), CATALOG, drafts=drafts,
                         latest_request_of=lambda addresses: None)
        self.assertIn("접수 건", chat.ask(ASK).answer.clarification)
        self.assertEqual(drafts.calls, [])

    def test_unknown_or_ambiguous_names_create_nothing(self):
        for name, c in (("없는 거래처", draft_classification(customer="없는거래처")), ("애매한 거래처", draft_classification(customer=CUSTOMER.name[:2])),
                        ("없는 품목", draft_classification(product="없는품목이름"))):
            with self.subTest(name):
                drafts = FakeDrafts()
                chat, _ = graph(drafts, {ASK: c})
                chat.ask(ASK, request_id="r-1")
                self.assertEqual(drafts.calls, [])

    def test_a_product_and_kind_are_optional(self):
        drafts = FakeDrafts()
        chat, _ = graph(drafts, {ASK: draft_classification(product=None, kind=None)})
        chat.ask(ASK, request_id="r-1")
        self.assertEqual(drafts.calls[0][1], DraftTopic(CUSTOMER.name, None, None, ASK))

    def test_a_request_the_user_cannot_see_is_reported_without_details(self):
        chat, _ = graph(FakeDrafts(error=KeyError("r-9")))
        answer = chat.ask(ASK, request_id="r-9").answer
        self.assertIn("접수 건을 찾을 수 없습니다", answer.text)
        self.assertIsNone(answer.draft)
        self.assertEqual(answer.sources, ())

    def test_a_model_failure_in_the_draft_step_is_reported_as_unavailable(self):
        chat, _ = graph(FakeDrafts(error=ClassifierUnavailableError("연결 실패")))
        result = chat.ask(ASK, request_id="r-1")
        self.assertTrue(result.model_unavailable)
        self.assertIn("이해하지 못했습니다", result.answer.text)

    def test_without_a_draft_service_the_request_is_not_supported(self):
        chat, _ = graph(None)
        self.assertIn("아직 지원하지 않습니다", chat.ask(ASK, request_id="r-1").answer.text)

    def test_draft_and_send_in_one_sentence_makes_the_draft_and_refuses_the_sending(self):
        text = f"{CUSTOMER.name}에 {ONION.name} 단가 확인 메일 초안 써서 보내줘"
        drafts = FakeDrafts()
        chat, _ = graph(drafts, {text: draft_classification()})
        answer = chat.ask(text, request_id="r-1").answer
        self.assertEqual(len(drafts.calls), 1)
        self.assertTrue(answer.refused)
        self.assertIn("조회와 초안 작성만", answer.text)

    def test_the_draft_path_still_reads_nothing_and_the_model_is_called_once_for_classification(self):
        drafts = FakeDrafts()
        chat, classifier = graph(drafts, facts=[fact()])
        chat.ask(ASK, request_id="r-1")
        self.assertEqual(len(classifier.calls), 1)


if __name__ == "__main__":
    unittest.main()
