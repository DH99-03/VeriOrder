import unittest
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from itertools import count
from pathlib import Path

from vibecoding_project.adapters.attachment_reader import read_attachment
from vibecoding_project.adapters.catalog_json import load_catalog
from vibecoding_project.adapters.eml_parser import parse_eml
from vibecoding_project.adapters.memory_order_repository import MemoryOrderRepository
from vibecoding_project.adapters.memory_outbound_repository import MemoryOutboundRepository
from vibecoding_project.adapters.memory_request_repository import MemoryRequestRepository
from vibecoding_project.domain.amendment import Verdict
from vibecoding_project.domain.catalog import CompanySettings
from vibecoding_project.domain.intake import receive_mail
from vibecoding_project.domain.order_extraction import ModelUnavailableError
from vibecoding_project.domain.orders import OrderHeader, OrderItem
from vibecoding_project.domain.outbound import OutboundKind, OutboundStatus, approve, send_approved
from vibecoding_project.domain.request import AiStage, RequestStatus
from vibecoding_project.domain.request_flow import TransitionError, change_status
from vibecoding_project.domain.roles import Actor, Role
from vibecoding_project.domain.validation import IssueCode
from vibecoding_project.domain.workflow import WorkflowContext, handle_incoming_mail, process_approved

D = Decimal
ROOT = Path(__file__).resolve().parents[1] / "fixtures"
CATALOG = load_catalog(ROOT / "catalog" / "products.json", ROOT / "catalog" / "customers.json")
SETTINGS = CompanySettings(tolerance_pct=D("10"))
NOW = datetime(2026, 10, 27, 9, 30, tzinfo=timezone.utc)
GENERAL = Actor("u-general", Role.GENERAL)
OWNER = "u-owner"


def field(value="", source="", ambiguous=False):
    return {"value": value, "source": source, "ambiguous": ambiguous}


def line(name, qty, unit, price, source):
    return {"product_name": field(name, source), "quantity": field(qty, source),
            "unit": field(unit, source), "unit_price": field(price, source) if price else field()}


def answer(po="", ship_to="", date_text="", currency="", lines=(), source="S1"):
    def pick(value, src):
        return field(value, src) if value else field()
    return {"po_number": pick(po, source), "ship_to": pick(ship_to, source), "desired_date": pick(date_text, source),
            "currency": pick(currency, source), "lines": list(lines)}


# flow_normal.eml 문장: 1 인사, 2 발주번호, 3 납품지·납기, 4 양파, 5 대파
NORMAL = answer("PO-FLOW-001", "가상시 가상구 샘플로 1", "2026-10-30", "원", [
    line("양파", "100", "kg", "1,200원", "S4"), line("대파", "40", "단", "2,800원", "S5")], source="S2")
NORMAL["ship_to"] = field("가상시 가상구 샘플로 1", "S3")
NORMAL["desired_date"] = field("2026-10-30", "S3")
NORMAL["currency"] = field("원", "S4")
# flow_missing.eml 문장: 1 인사, 2 양파 10, 3 대파
MISSING = answer(lines=[line("양파", "10", "", "", "S2"), line("대파", "", "", "", "S3")])
# flow_revised.eml 문장: 1 발주번호 안내, 2 양파 150kg
REVISED = answer("PO-FLOW-001", lines=[line("양파", "150", "kg", "", "S2")])


class ScriptedModel:
    def __init__(self, data=None, error=None):
        self.data, self.error, self.calls = data, error, 0

    def extract(self, sources):
        self.calls += 1
        if self.error:
            raise self.error
        return self.data


class FakeSender:
    def __init__(self):
        self.calls = []

    def send(self, to_address, subject, body):
        self.calls.append((to_address, subject, body))


class World:
    def __init__(self):
        self.requests, self.orders, self.outbound = MemoryRequestRepository(), MemoryOrderRepository(), MemoryOutboundRepository()
        self.rids, self.oids = count(1), count(1)

    def context(self, model) -> WorkflowContext:
        return WorkflowContext(
            requests=self.requests, orders=self.orders, outbound=self.outbound, catalog=CATALOG, settings=SETTINGS,
            parse=parse_eml, read_attachment=read_attachment, model=model, model_name="fake",
            new_request_id=lambda: f"req-{next(self.rids)}", new_outbound_id=lambda: f"ob-{next(self.oids)}",
        )

    def handle(self, name, data=None, error=None, at=NOW):
        model = ScriptedModel(data, error)
        raw = (ROOT / "mail" / name).read_bytes()
        return handle_incoming_mail(self.context(model), raw, now=at, owner_id=OWNER), model


EMPTY = answer()  # 인사말만 있어 읽은 품목이 없는 메일


class EmptyOrderTest(unittest.TestCase):
    def test_품목을_하나도_못_읽으면_거래처가_맞아도_확인_필요로_남는다(self):
        w = World()
        result, _ = w.handle("flow_normal.eml", EMPTY)  # 거래처는 등록된 가상식당이지만 읽은 품목이 없다
        self.assertEqual(result.customer.status, "matched")
        self.assertEqual(result.normalized.lines, ())
        self.assertEqual(result.request.ai_stage, AiStage.NEEDS_REVIEW)  # 조용히 "추출됨"이 되어 정상 주문처럼 보이지 않게 한다

    def test_품목이_있으면_예전처럼_추출됨이다(self):
        result, _ = World().handle("flow_normal.eml", NORMAL)
        self.assertEqual(result.request.ai_stage, AiStage.EXTRACTED)


class FourSituationsTest(unittest.TestCase):
    def test_normal_mail_is_extracted_matched_and_validated_without_questions(self):
        w = World()
        result, _ = w.handle("flow_normal.eml", NORMAL)
        self.assertFalse(result.duplicate)
        self.assertEqual(result.request.status, RequestStatus.APPLIED)
        self.assertEqual(result.request.ai_stage, AiStage.EXTRACTED)
        self.assertEqual((result.customer.status, result.customer.customer.id), ("matched", "C001"))
        self.assertEqual([p.id for p in result.products], ["P001", "P002"])
        self.assertTrue(all(check.ok for check in result.checks))
        self.assertEqual(result.checks[0].base_quantity, D("100"))
        self.assertEqual(result.judgement.verdict, Verdict.NEW)
        self.assertIsNone(result.draft)
        self.assertEqual(w.outbound.all(), [])

    def test_missing_values_queue_a_question_draft_waiting_for_approval(self):
        w = World()
        result, _ = w.handle("flow_missing.eml", MISSING)
        self.assertEqual(result.request.ai_stage, AiStage.NEEDS_REVIEW)
        draft = result.draft
        self.assertEqual((draft.kind, draft.status, draft.created_by), (OutboundKind.QUESTION, OutboundStatus.PENDING, "ai"))
        self.assertEqual(draft.to_address, "order@gasang-sikdang.example")
        self.assertEqual(draft.subject, "Re: 급한 주문입니다")
        self.assertIn("안녕하세요, 가상식당님.", draft.body)
        self.assertIn("1. 양파: 단위를 알려 주세요.", draft.body)
        self.assertIn("2. 대파: 수량을 알려 주세요.", draft.body)
        self.assertEqual(w.outbound.pending(), [draft])
        self.assertEqual(result.request.status, RequestStatus.APPLIED)

    def test_revised_mail_is_judged_an_amendment_with_before_and_after(self):
        w = World()
        original, _ = w.handle("flow_normal.eml", NORMAL)
        result, _ = w.handle("flow_revised.eml", REVISED, at=NOW + timedelta(hours=4))
        judgement = result.judgement
        self.assertEqual((judgement.verdict, judgement.target_request_id, judgement.via),
                         (Verdict.AMENDMENT, original.request.request_id, "reply"))
        self.assertEqual([(c.key, c.field, c.before, c.after) for c in judgement.changes], [("P001", "quantity", "100", "150")])
        self.assertIsNone(result.draft)
        self.assertEqual(result.request.status, RequestStatus.APPLIED)

    def test_resend_with_a_new_message_id_is_judged_a_duplicate_and_asks_nothing(self):
        w = World()
        original, _ = w.handle("flow_normal.eml", NORMAL)
        result, _ = w.handle("flow_duplicate.eml", NORMAL, at=NOW + timedelta(hours=1))
        self.assertEqual((result.judgement.verdict, result.judgement.target_request_id),
                         (Verdict.DUPLICATE, original.request.request_id))
        self.assertIsNone(result.draft)


class ReviewFlagsTest(unittest.TestCase):
    """줄별 검증과 거래처 식별 결과도 AI 단계에 반영된다. 모두 통과해야만 extracted다."""

    def price_changed(self, price: str) -> dict:
        data = {**NORMAL, "lines": [line("양파", "100", "kg", price, "S4"), NORMAL["lines"][1]]}
        return data

    def test_price_outside_the_tolerance_needs_review(self):
        w = World()
        result, _ = w.handle("flow_normal.eml", self.price_changed("2,000원"))
        self.assertEqual(result.request.ai_stage, AiStage.NEEDS_REVIEW)
        self.assertFalse(result.checks[0].ok)
        self.assertEqual(w.requests.get(result.request.request_id).ai_stage, AiStage.NEEDS_REVIEW)

    def test_price_on_the_boundary_stays_extracted(self):
        result, _ = World().handle("flow_normal.eml", self.price_changed("1,320원"))  # 계약 1200의 +10%
        self.assertEqual(result.request.ai_stage, AiStage.EXTRACTED)

    def test_product_that_is_not_in_the_catalog_needs_review(self):
        data = {**NORMAL, "lines": [line("고수", "10", "kg", "1,000원", "S4"), NORMAL["lines"][1]]}
        result, _ = World().handle("flow_normal.eml", data)
        self.assertEqual(result.request.ai_stage, AiStage.NEEDS_REVIEW)
        self.assertIsNone(result.products[0])

    def test_unset_tolerance_needs_review_instead_of_passing_silently(self):
        w = World()
        ctx = replace(w.context(ScriptedModel(NORMAL)), settings=CompanySettings(tolerance_pct=None))
        raw = (ROOT / "mail" / "flow_normal.eml").read_bytes()
        result = handle_incoming_mail(ctx, raw, now=NOW, owner_id=OWNER)
        self.assertEqual(result.request.ai_stage, AiStage.NEEDS_REVIEW)
        self.assertTrue(all(IssueCode.TOLERANCE_UNSET in {i.code for i in c.issues} for c in result.checks))

    def test_already_flagged_request_stays_flagged(self):
        result, _ = World().handle("flow_missing.eml", MISSING)
        self.assertEqual(result.request.ai_stage, AiStage.NEEDS_REVIEW)


class DuplicateIntakeTest(unittest.TestCase):
    def test_the_same_mail_again_is_not_processed_twice(self):
        w = World()
        first, model1 = w.handle("flow_normal.eml", NORMAL)
        second, model2 = w.handle("flow_normal.eml", NORMAL)
        self.assertTrue(second.duplicate)
        self.assertIn("이미 접수", second.notice)
        self.assertEqual(second.request.request_id, first.request.request_id)
        self.assertEqual(model2.calls, 0)
        self.assertEqual(len(w.requests.extractions(first.request.request_id)), 1)
        self.assertIsNone(second.judgement)

    def test_a_request_that_was_received_but_never_processed_is_picked_up(self):
        w = World()
        raw = (ROOT / "mail" / "flow_normal.eml").read_bytes()
        stuck = receive_mail(raw, w.requests, now=NOW, new_id=lambda: "req-0", parse=parse_eml, owner_id=OWNER).request
        result, model = w.handle("flow_normal.eml", NORMAL)
        self.assertEqual(result.request.request_id, stuck.request_id)
        self.assertEqual(model.calls, 1)
        self.assertEqual(result.request.ai_stage, AiStage.EXTRACTED)


class EdgeCasesTest(unittest.TestCase):
    def test_unknown_sender_is_marked_and_the_flow_goes_on(self):
        w = World()
        raw = (ROOT / "mail" / "order_normal.eml").read_bytes()  # 카탈로그에 없는 발신 주소
        result = handle_incoming_mail(w.context(ScriptedModel(NORMAL)), raw, now=NOW, owner_id=OWNER)
        self.assertEqual((result.customer.status, result.customer.customer), ("none", None))
        self.assertIsNotNone(result.normalized)
        self.assertEqual(result.request.ai_stage, AiStage.NEEDS_REVIEW)  # 담당자가 거래처를 골라야 한다

    def test_unknown_sender_gets_the_generic_greeting_in_questions(self):
        w = World()
        raw = (ROOT / "mail" / "order_missing.eml").read_bytes()
        result = handle_incoming_mail(w.context(ScriptedModel(MISSING)), raw, now=NOW, owner_id=OWNER)
        self.assertTrue(result.draft.body.startswith("안녕하세요, 담당자님."))

    def test_model_failure_leaves_a_reviewable_request_without_questions(self):
        w = World()
        result, _ = w.handle("flow_normal.eml", error=ModelUnavailableError("시간 초과"))
        self.assertEqual(result.request.ai_stage, AiStage.NEEDS_REVIEW)
        self.assertIsNone(result.draft)
        self.assertEqual(result.judgement.verdict, Verdict.NEW)
        self.assertEqual(w.requests.extractions(result.request.request_id)[0].status, "failed")

    def test_same_input_gives_same_result(self):
        first, _ = World().handle("flow_missing.eml", MISSING)
        second, _ = World().handle("flow_missing.eml", MISSING)
        self.assertEqual(first, second)


class ApprovalAndRegistrationTest(unittest.TestCase):
    HEADER = OrderHeader("PO-FLOW-001", "가상시 가상구 샘플로 1", date(2026, 10, 30), "KRW")
    ITEMS = (OrderItem("P001", D("100"), "kg", D("100"), D("1200")), OrderItem("P002", D("40"), "단", D("40"), D("2800")))

    def register(self, w, request_id, **changes):
        numbers = count(1)
        args = dict(customer_id="C001", header=self.HEADER, items=self.ITEMS, idempotency_key="k1", at=NOW,
                    new_order_id=lambda: f"o-{next(numbers)}", new_order_number=lambda: f"SO-{next(numbers):03d}")
        args.update(changes)
        return process_approved(w.requests, w.orders, request_id, **args)

    def test_approved_request_is_registered_and_completed_with_an_order_number(self):
        w = World()
        request_id = w.handle("flow_normal.eml", NORMAL)[0].request.request_id
        change_status(w.requests, request_id, RequestStatus.APPROVED, actor=GENERAL, at=NOW)
        outcome = self.register(w, request_id)
        self.assertTrue(outcome.ok)
        done = w.requests.get(request_id)
        self.assertEqual((done.status, done.order_number), (RequestStatus.COMPLETED, outcome.order.order_number))
        self.assertEqual([e.to_status for e in w.requests.history(request_id)],
                         [RequestStatus.APPLIED, RequestStatus.APPROVED, RequestStatus.PROCESSING, RequestStatus.COMPLETED])

    def test_registering_again_with_the_same_key_changes_nothing(self):
        w = World()
        request_id = w.handle("flow_normal.eml", NORMAL)[0].request.request_id
        change_status(w.requests, request_id, RequestStatus.APPROVED, actor=GENERAL, at=NOW)
        first = self.register(w, request_id)
        lines = len(w.requests.history(request_id))
        second = self.register(w, request_id)
        self.assertEqual(second.order, first.order)
        self.assertEqual(len(w.orders.all()), 1)
        self.assertEqual(len(w.requests.history(request_id)), lines)

    def test_a_request_nobody_approved_cannot_be_registered(self):
        w = World()
        request_id = w.handle("flow_normal.eml", NORMAL)[0].request.request_id
        with self.assertRaises(TransitionError):
            self.register(w, request_id)
        self.assertEqual(w.orders.all(), [])
        self.assertEqual(w.requests.get(request_id).status, RequestStatus.APPLIED)

    def test_bad_items_keep_the_request_processing_so_it_can_be_retried(self):
        w = World()
        request_id = w.handle("flow_normal.eml", NORMAL)[0].request.request_id
        change_status(w.requests, request_id, RequestStatus.APPROVED, actor=GENERAL, at=NOW)
        failed = self.register(w, request_id, items=())
        self.assertFalse(failed.ok)
        self.assertEqual(w.requests.get(request_id).status, RequestStatus.PROCESSING)
        self.assertTrue(self.register(w, request_id).ok)
        self.assertEqual(w.requests.get(request_id).status, RequestStatus.COMPLETED)


class NothingIsSentWithoutApprovalTest(unittest.TestCase):
    def test_question_goes_out_only_after_a_person_approves_it(self):
        w, sender = World(), FakeSender()
        result, _ = w.handle("flow_missing.eml", MISSING)
        self.assertEqual(sender.calls, [])
        approve(w.outbound, result.draft.outbound_id, GENERAL, NOW)
        self.assertEqual(sender.calls, [])
        send_approved(w.outbound, w.requests, result.draft.outbound_id, sender=sender, at=NOW)
        self.assertEqual(len(sender.calls), 1)
        self.assertEqual(w.requests.get(result.request.request_id).ai_stage, AiStage.WAITING_FOR_ANSWER)


if __name__ == "__main__":
    unittest.main()
