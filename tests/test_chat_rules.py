import unittest
from datetime import date
from decimal import Decimal

from tests.test_validation import CATALOG
from vibecoding_project.domain.chat import (
    AgreementFact, AgreementKind, ChatInputError, ChatIntent, ChatTurn, Classification)
from vibecoding_project.domain.chat_rules import (
    MAX_HISTORY_TURNS, MAX_QUESTION_CHARS, answer_clarify, answer_current, answer_evidence, answer_not_found,
    answer_out_of_scope, answer_refusal, answer_unavailable, answer_unsupported, check_question, format_value, has_action_request, match_customer, screen_for,
    resolve_entities, trim_history)

D = Decimal
CUSTOMERS = CATALOG.customers
FIRST = CUSTOMERS[0]
ONION = next(p for p in CATALOG.products if p.name == "양파")


def fact(value="1400", state="current", kind=AgreementKind.UNIT_PRICE, mail="m-now", **changes) -> AgreementFact:
    base = AgreementFact("a-1", FIRST.id, ONION.id, kind, D(value), None, "kg", "KRW", "한 줄 설명", state, mail, "r-1")
    from dataclasses import replace
    return replace(base, **changes)


def ready(kind=AgreementKind.UNIT_PRICE):
    return resolve_entities(Classification(ChatIntent.CURRENT_VALUE, FIRST.name, "양파", kind), CATALOG, {})


class CheckQuestionTest(unittest.TestCase):
    def test_trims_and_returns_the_question(self):
        self.assertEqual(check_question("  양파 단가?  "), "양파 단가?")

    def test_empty_and_blank_are_refused_with_where_cause_and_hint(self):
        for text in ("", "   ", "\n\t"):
            with self.subTest(repr(text)):
                with self.assertRaises(ChatInputError) as caught:
                    check_question(text)
                self.assertIn("해결", str(caught.exception))

    def test_boundary_length_is_allowed_and_one_more_is_refused(self):
        self.assertEqual(len(check_question("가" * MAX_QUESTION_CHARS)), MAX_QUESTION_CHARS)
        with self.assertRaises(ChatInputError):
            check_question("가" * (MAX_QUESTION_CHARS + 1))

    def test_control_characters_are_refused(self):
        with self.assertRaises(ChatInputError):
            check_question("양파\x00단가")


class TrimHistoryTest(unittest.TestCase):
    def test_keeps_only_the_latest_turns(self):
        history = [ChatTurn("user" if i % 2 == 0 else "assistant", str(i)) for i in range(MAX_HISTORY_TURNS * 2 + 4)]
        kept = trim_history(history)
        self.assertEqual(len(kept), MAX_HISTORY_TURNS * 2)
        self.assertEqual(kept[-1].text, str(len(history) - 1))

    def test_short_history_is_unchanged_and_bad_roles_are_dropped(self):
        history = [ChatTurn("user", "a"), ChatTurn("system", "무시"), ChatTurn("assistant", "b")]
        self.assertEqual([t.text for t in trim_history(history)], ["a", "b"])


class ActionRequestTest(unittest.TestCase):
    def test_orders_are_detected(self):
        for text in ("PO-FLOW-001 주문 등록해줘", "가상식당에 메일 보내줘", "양파 단가 1,500원으로 합의 저장해줘",
                     "이 요청 승인해 주세요", "단가를 수정해줘", "주문 삭제해줘", "양파 단가 알려주고 주문도 등록해줘"):
            with self.subTest(text):
                self.assertTrue(has_action_request(text))

    def test_orders_with_a_particle_or_a_polite_ending_are_detected(self):
        # 새 문장 평가(fixtures/chat/eval_questions_fresh.json G19)에서 "발송도 해 줘"를 놓친 것을 고쳤다
        for text in ("양파 단가 알려주고 그 메일 발송도 해 줘", "주문까지 등록해 줘", "이 주문 등록 부탁해요",
                     "그 메일 발송해 주시겠어요?", "단가 저장해 줄 수 있어요?"):
            with self.subTest(text):
                self.assertTrue(has_action_request(text))

    def test_questions_that_only_mention_the_words_are_not_orders(self):
        for text in ("양파 단가 얼마야?", "그 단가 어느 메일에서 합의했어?", "주문 등록은 언제 됐어?",
                     "단가가 수정된 적 있어?", "메일 발송 내역 알려줘", "등록 부탁한 주문이 어떻게 됐어?", "발송도 됐는지 알려줘"):
            with self.subTest(text):
                self.assertFalse(has_action_request(text))


class MatchCustomerTest(unittest.TestCase):
    def test_exact_name_ignores_case_and_spacing(self):
        result = match_customer(f"  {FIRST.name.upper()}  ", CUSTOMERS)
        self.assertEqual((result.status, result.customer.id), ("matched", FIRST.id))

    def test_partial_name_is_never_picked_automatically(self):
        partial = FIRST.name[:2]
        result = match_customer(partial, CUSTOMERS)
        self.assertIn(result.status, ("ambiguous", "none"))
        self.assertIsNone(result.customer)
        if result.status == "ambiguous":
            self.assertIn(FIRST, result.candidates)

    def test_unknown_and_empty_names_are_none(self):
        self.assertEqual(match_customer("없는거래처", CUSTOMERS).status, "none")
        self.assertEqual(match_customer("  ", CUSTOMERS).status, "none")


class ResolveEntitiesTest(unittest.TestCase):
    def test_exact_customer_product_and_kind_are_ready(self):
        resolution = ready()
        self.assertEqual((resolution.status, resolution.customer.id, resolution.product.id, resolution.kind),
                         ("ready", FIRST.id, ONION.id, AgreementKind.UNIT_PRICE))

    def test_missing_customer_or_kind_asks_back_without_guessing(self):
        for classification in (Classification(ChatIntent.CURRENT_VALUE, None, "양파", AgreementKind.UNIT_PRICE),
                               Classification(ChatIntent.CURRENT_VALUE, FIRST.name, "양파", None)):
            with self.subTest(classification):
                resolution = resolve_entities(classification, CATALOG, {})
                self.assertEqual(resolution.status, "clarify")
                self.assertTrue(resolution.message)

    def test_price_without_a_product_asks_back_but_delivery_date_does_not_need_one(self):
        self.assertEqual(resolve_entities(Classification(ChatIntent.CURRENT_VALUE, FIRST.name, None, AgreementKind.UNIT_PRICE), CATALOG, {}).status, "clarify")
        free = resolve_entities(Classification(ChatIntent.CURRENT_VALUE, FIRST.name, None, AgreementKind.DELIVERY_DATE), CATALOG, {})
        self.assertEqual((free.status, free.product), ("ready", None))

    def test_unknown_customer_or_product_is_not_found(self):
        self.assertEqual(resolve_entities(Classification(ChatIntent.CURRENT_VALUE, "없는거래처", "양파", AgreementKind.UNIT_PRICE), CATALOG, {}).status, "not_found")
        self.assertEqual(resolve_entities(Classification(ChatIntent.CURRENT_VALUE, FIRST.name, "없는품목이름", AgreementKind.UNIT_PRICE), CATALOG, {}).status, "not_found")

    def test_learned_alias_resolves_the_product(self):
        resolution = resolve_entities(Classification(ChatIntent.CURRENT_VALUE, FIRST.name, "깐양파닷", AgreementKind.UNIT_PRICE),
                                      CATALOG, {"깐양파닷": ONION.id})
        self.assertEqual(resolution.product.id, ONION.id)


class FormatValueTest(unittest.TestCase):
    def test_numbers_come_only_from_the_stored_value(self):
        self.assertEqual(format_value(fact("1400")), "1,400원")
        self.assertEqual(format_value(fact("1400.50")), "1,400.5원")
        self.assertEqual(format_value(fact("0.5")), "0.5원")
        self.assertEqual(format_value(fact("0")), "0원")
        self.assertEqual(format_value(fact("20", kind=AgreementKind.QUANTITY, currency=None)), "20kg")
        self.assertEqual(format_value(fact("5.4", currency="USD")), "5.4 USD")

    def test_date_and_other_kinds(self):
        delivery = fact(kind=AgreementKind.DELIVERY_DATE, value_number=None, value_date=date(2026, 11, 30))
        self.assertEqual(format_value(delivery), "2026-11-30")
        self.assertEqual(format_value(fact(kind=AgreementKind.OTHER, value_number=None, summary="매주 월요일 납품")), "매주 월요일 납품")


class AnswerTest(unittest.TestCase):
    def test_current_answer_has_the_stored_value_and_the_source_mail(self):
        answer = answer_current(ready(), fact("1400"))
        self.assertEqual(answer.intent, ChatIntent.CURRENT_VALUE)
        self.assertIn("1,400원", answer.text)
        self.assertIn(FIRST.name, answer.text)
        self.assertEqual([(s.kind, s.id) for s in answer.sources], [("mail", "m-now")])
        self.assertFalse(answer.refused)

    def test_evidence_answer_marks_previous_values_as_superseded_with_their_mails(self):
        answer = answer_evidence(ready(), fact("1400", mail="m-now"), (fact("1300", state="superseded", mail="m-old"),))
        self.assertIn("1,400원", answer.text)
        self.assertIn("이전 합의", answer.text)
        self.assertIn("1,300원", answer.text)
        self.assertIn("대체됨", answer.text)
        self.assertEqual([s.id for s in answer.sources], ["m-now", "m-old"])

    def test_evidence_without_previous_values_says_so_without_inventing_numbers(self):
        answer = answer_evidence(ready(), fact("1400"), ())
        self.assertIn("이전 합의가 없습니다", answer.text)
        self.assertNotIn("1,300", answer.text)

    def test_not_found_has_no_numbers_and_no_sources(self):
        answer = answer_not_found(ChatIntent.CURRENT_VALUE)
        self.assertIn("확인할 수 없음", answer.text)
        self.assertEqual((answer.sources, any(c.isdigit() for c in answer.text)), ((), False))

    def test_refusal_does_not_execute_anything_and_points_to_the_screens(self):
        answer = answer_refusal()
        self.assertTrue(answer.refused)
        self.assertEqual(answer.intent, ChatIntent.ACTION_REQUEST)
        self.assertIn("주문", answer.text)

    def test_mixed_question_keeps_the_lookup_and_adds_the_refusal(self):
        answer = answer_refusal(answer_current(ready(), fact("1400")))
        self.assertIn("1,400원", answer.text)
        self.assertIn("등록", answer.text)
        self.assertTrue(answer.refused)
        self.assertEqual([s.id for s in answer.sources], ["m-now"])

    def test_unsupported_intents_and_the_model_failure_notice_have_no_numbers(self):
        for intent in (ChatIntent.STATUS, ChatIntent.DRAFT_REQUEST):
            answer = answer_unsupported(intent)
            self.assertIn("아직 지원하지 않습니다", answer.text)
            self.assertEqual(answer.intent, intent)
        notice = answer_unavailable()
        self.assertIn("바뀌지 않았습니다", notice.text)
        self.assertEqual(notice.sources, ())

    def test_clarify_and_out_of_scope(self):
        self.assertEqual(answer_clarify("어느 거래처인가요?").clarification, "어느 거래처인가요?")
        self.assertEqual(answer_out_of_scope().intent, ChatIntent.OUT_OF_SCOPE)


class ScreenHintTest(unittest.TestCase):
    """챗봇이 답하지 않는 화면 정보("승인 대기" 등)를 물으면 어디서 확인하는지 알려 준다(조각 33)."""

    def test_questions_about_other_screens_name_the_screen(self):
        cases = {
            "승인 대기 중인 메일 있어?": "접수함",
            "아직 안 보낸 보낼 메일 있어?": "보낼 메일함",
            "오늘 들어온 새 메일 몇 건이야?": "접수함",
            "등록된 주문 목록 보여줘": "주문 화면",
            "시세 대비 편차가 얼마야?": "분석 화면",
            "허용 오차가 몇 %야?": "회사 설정 화면",
            "Gmail 연결 상태 알려줘": "설정의 메일 연결 화면",
        }
        for question, screen in cases.items():
            with self.subTest(question):
                self.assertEqual(screen_for(question), screen)

    def test_agreement_lookups_and_small_talk_get_no_screen(self):
        for question in ("가상식당 양파 지금 단가 얼마야?", "그 단가 어느 메일에서 합의했어?", "주문 등록해줘", "오늘 날씨 어때?", ""):
            with self.subTest(question):
                self.assertIsNone(screen_for(question))

    def test_out_of_scope_answer_points_to_the_screen_without_numbers(self):
        answer = answer_out_of_scope("승인 대기 중인 메일 있어?")
        self.assertEqual(answer.intent, ChatIntent.OUT_OF_SCOPE)
        self.assertIn("접수함에서 확인해 주세요", answer.text)
        self.assertNotIn("관련 없는", answer.text)  # 업무 질문인데 "업무와 관련 없다"고 하면 안 된다
        self.assertFalse(any(ch.isdigit() for ch in answer.text))

    def test_without_a_screen_the_old_out_of_scope_text_stays(self):
        self.assertIn("관련 없는 질문", answer_out_of_scope("오늘 날씨 어때?").text)
        self.assertEqual(answer_out_of_scope().text, answer_out_of_scope("").text)

    def test_a_status_question_about_a_screen_gets_the_screen_not_the_negotiation_notice(self):
        # 실제 모델이 "승인 대기 중인 메일 있어?"를 status로 분류한다. 협의 상태를 물은 것이 아니므로 "협의 상태 질문은…"이라 답하면 어색하다
        answer = answer_unsupported(ChatIntent.STATUS, "승인 대기 중인 메일 있어?")
        self.assertEqual(answer.intent, ChatIntent.STATUS)
        self.assertIn("접수함에서 확인해 주세요", answer.text)
        self.assertNotIn("협의 상태", answer.text)

    def test_a_real_status_question_and_draft_requests_keep_their_notice(self):
        self.assertIn("아직 지원하지 않습니다", answer_unsupported(ChatIntent.STATUS, "협의 어디까지 됐어?").text)
        self.assertEqual(answer_unsupported(ChatIntent.STATUS).text, answer_unsupported(ChatIntent.STATUS, "협의 어디까지 됐어?").text)
        self.assertIn("아직 지원하지 않습니다", answer_unsupported(ChatIntent.DRAFT_REQUEST, "승인 대기함에 올릴 초안 써줘").text)

    def test_a_value_from_an_approved_order_says_so_in_the_answer_and_the_source_label(self):
        order = fact("1200", origin="order")
        current = answer_current(ready(), order)
        self.assertIn("승인한 주문", current.text)
        self.assertEqual([s.label for s in current.sources], ["승인한 주문의 근거 메일"])
        evidence = answer_evidence(ready(), order, (fact("1100", state="superseded", origin="order", mail="m-old"),))
        self.assertEqual([s.label for s in evidence.sources], ["현재 승인한 주문의 근거 메일", "이전 승인한 주문의 근거 메일"])
        self.assertIn("이전 승인한 주문(대체됨)", evidence.text)
        self.assertIn("합의", answer_current(ready(), fact("1400")).text)


if __name__ == "__main__":
    unittest.main()
