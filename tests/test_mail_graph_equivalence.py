"""메일 처리 그래프가 기존 직선 흐름(handle_incoming_mail)과 **같은 결과**를 내는지 같은 입력으로 비교한다(spec SC-509)."""
import unittest
from dataclasses import replace

from tests.test_workflow import (
    MISSING, NORMAL, NOW, OWNER, REVISED, ROOT, ScriptedModel, World, parse_eml, receive_mail)
from vibecoding_project.adapters.graphs.mail_graph import MailGraph
from vibecoding_project.domain.catalog import CompanySettings
from vibecoding_project.domain.order_extraction import ModelUnavailableError
from vibecoding_project.domain.workflow import handle_incoming_mail

D_TOL = CompanySettings(tolerance_pct=None)


def old(world, name, data=None, error=None, owner=OWNER):
    raw = (ROOT / "mail" / name).read_bytes()
    return handle_incoming_mail(world.context(ScriptedModel(data, error)), raw, now=NOW, owner_id=owner)


def new(world, name, data=None, error=None, owner=OWNER):
    raw = (ROOT / "mail" / name).read_bytes()
    return MailGraph(world.context(ScriptedModel(data, error))).handle(raw, now=NOW, owner_id=owner)


def state(world):
    """두 세계가 같은 저장 상태에 이르렀는지 비교하는 값(요청, 요청 기록, 추출 기록, 첨부, 대기함)."""
    requests = world.requests.all()
    return {
        "requests": requests,
        "history": {r.request_id: world.requests.history(r.request_id) for r in requests},
        "extractions": {r.request_id: world.requests.extractions(r.request_id) for r in requests},
        "attachments": {r.request_id: world.requests.attachments(r.request_id) for r in requests},
        "outbound": world.outbound.all(),
    }


class SameResultTest(unittest.TestCase):
    def assert_same(self, *steps):
        """steps: (메일 이름, 분류기 데이터, 오류) 목록. 두 세계에 차례로 넣고 결과와 저장 상태를 비교한다."""
        a, b = World(), World()
        for name, data, error in steps:
            result_old, result_new = old(a, name, data, error), new(b, name, data, error)
            self.assertEqual(result_old, result_new.result, name)
        self.assertEqual(state(a), state(b))

    def test_normal_mail(self):
        self.assert_same(("flow_normal.eml", NORMAL, None))

    def test_missing_values_queue_a_question_draft(self):
        self.assert_same(("flow_missing.eml", MISSING, None))

    def test_revised_mail_after_the_original_is_an_amendment(self):
        self.assert_same(("flow_normal.eml", NORMAL, None), ("flow_revised.eml", REVISED, None))

    def test_resend_with_a_new_message_id_is_a_duplicate(self):
        self.assert_same(("flow_normal.eml", NORMAL, None), ("flow_duplicate.eml", NORMAL, None))

    def test_the_same_mail_twice_is_not_processed_twice(self):
        self.assert_same(("flow_normal.eml", NORMAL, None), ("flow_normal.eml", NORMAL, None))

    def test_model_failure_leaves_a_reviewable_request(self):
        self.assert_same(("flow_normal.eml", None, ModelUnavailableError("시간 초과")))

    def test_unknown_sender_needs_review(self):
        self.assert_same(("order_normal.eml", NORMAL, None))

    def test_a_request_received_but_never_processed_is_picked_up(self):
        a, b = World(), World()
        raw = (ROOT / "mail" / "flow_normal.eml").read_bytes()
        for world in (a, b):
            receive_mail(raw, world.requests, now=NOW, new_id=lambda: "req-0", parse=parse_eml, owner_id=OWNER)
        self.assertEqual(old(a, "flow_normal.eml", NORMAL), new(b, "flow_normal.eml", NORMAL).result)
        self.assertEqual(state(a), state(b))

    def test_tolerance_unset_needs_review_in_both(self):
        a, b = World(), World()
        raw = (ROOT / "mail" / "flow_normal.eml").read_bytes()
        ctx_a = replace(a.context(ScriptedModel(NORMAL)), settings=D_TOL)
        ctx_b = replace(b.context(ScriptedModel(NORMAL)), settings=D_TOL)
        self.assertEqual(handle_incoming_mail(ctx_a, raw, now=NOW, owner_id=OWNER), MailGraph(ctx_b).handle(raw, now=NOW, owner_id=OWNER).result)

    def test_another_owner_is_refused_the_same_way(self):
        from vibecoding_project.domain.intake import ForeignMailError

        for run in (old, new):
            world = World()
            run(world, "flow_normal.eml", NORMAL)
            with self.assertRaises(ForeignMailError):
                run(world, "flow_normal.eml", NORMAL, owner="u-someone-else")


class StepRecordTest(unittest.TestCase):
    def test_a_normal_mail_records_every_step_in_order(self):
        result = new(World(), "flow_normal.eml", NORMAL)
        self.assertEqual([s.name for s in result.steps], ["intake", "process", "match", "validate", "judge", "review", "draft", "finalize"])
        self.assertTrue(all(s.duration_ms >= 0 for s in result.steps))

    def test_a_duplicate_stops_after_intake(self):
        world = World()
        new(world, "flow_normal.eml", NORMAL)
        again = new(world, "flow_normal.eml", NORMAL)
        self.assertEqual([s.name for s in again.steps], ["intake", "finalize"])
        self.assertIn("duplicate", again.steps[0].summary)

    def test_the_trace_has_neither_the_mail_text_nor_secrets(self):
        result = new(World(), "flow_normal.eml", NORMAL)
        text = " ".join(s.summary for s in result.steps)
        raw_body = (ROOT / "mail" / "flow_normal.eml").read_text(encoding="utf-8", errors="ignore")
        self.assertNotIn("PO-FLOW-001", text)
        self.assertNotIn(raw_body[:60], text)

    def test_a_failing_step_is_not_hidden(self):
        class Broken(ScriptedModel):
            def extract(self, sources):
                raise RuntimeError("예상 못한 오류")

        world = World()
        raw = (ROOT / "mail" / "flow_normal.eml").read_bytes()
        with self.assertRaises(RuntimeError):
            MailGraph(world.context(Broken())).handle(raw, now=NOW, owner_id=OWNER)


if __name__ == "__main__":
    unittest.main()
