import unittest
from datetime import datetime, timezone
from itertools import count

from vibecoding_project.adapters.memory_outbound_repository import MemoryOutboundRepository
from vibecoding_project.adapters.memory_request_repository import MemoryRequestRepository
from vibecoding_project.domain.outbound import (
    MailSendError,
    OutboundError,
    OutboundKind,
    OutboundStatus,
    approve,
    queue_draft,
    reject,
    send_approved,
)
from vibecoding_project.domain.request import AiStage, IntakeRequest, RequestStatus
from vibecoding_project.domain.request_flow import ConcurrentChangeError
from vibecoding_project.domain.roles import Actor, Role

T0 = datetime(2026, 5, 11, 9, 0, tzinfo=timezone.utc)
T1 = datetime(2026, 5, 11, 10, 0, tzinfo=timezone.utc)
GENERAL = Actor("u-general", Role.GENERAL)


class FakeSender:
    def __init__(self, failures=0):
        self.calls, self.failures = [], failures

    def send(self, to_address, subject, body):
        self.calls.append((to_address, subject, body))
        if self.failures:
            self.failures -= 1
            raise MailSendError("메일 서버 연결 실패")


def world():
    requests, outbound = MemoryRequestRepository(), MemoryOutboundRepository()
    requests.add(IntakeRequest("req-1", "m1@sample.example", "buyer@sample.example", "주문", T0,
                               RequestStatus.APPLIED, AiStage.NEEDS_REVIEW, b"raw"), at=T0)
    return requests, outbound


def queue(outbound, created_by="ai", kind=OutboundKind.QUESTION, **changes):
    ids = count(1)
    args = dict(request_id="req-1", kind=kind, to_address="buyer@sample.example", subject="Re: 주문",
                body="질문입니다.", created_by=created_by, new_id=lambda: f"ob-{next(ids)}")
    args.update(changes)
    return queue_draft(outbound, **args)


class QueueDraftTest(unittest.TestCase):
    def test_every_draft_starts_pending_whoever_made_it(self):
        for creator in ("ai", "chatbot", "u-general"):
            with self.subTest(creator):
                mail = queue(MemoryOutboundRepository(), created_by=creator)
                self.assertEqual(mail.status, OutboundStatus.PENDING)
                self.assertIsNone(mail.decided_by)
                self.assertIsNone(mail.sent_at)

    def test_blank_recipient_body_or_creator_is_refused(self):
        for changes in ({"to_address": " "}, {"body": ""}, {"created_by": ""}):
            with self.subTest(changes):
                repo = MemoryOutboundRepository()
                with self.assertRaises(OutboundError) as raised:
                    queue(repo, **changes)
                self.assertIn("확인", str(raised.exception))
                self.assertEqual(repo.all(), [])

    def test_pending_lists_only_waiting_mails_in_order(self):
        repo = MemoryOutboundRepository()
        ids = count(1)
        for _ in range(3):
            queue_draft(repo, request_id="req-1", kind=OutboundKind.QUESTION, to_address="a@b.example", subject="s",
                        body="b", created_by="ai", new_id=lambda: f"ob-{next(ids)}")
        approve(repo, "ob-2", GENERAL, T1)
        self.assertEqual([m.outbound_id for m in repo.pending()], ["ob-1", "ob-3"])


class ApproveRejectTest(unittest.TestCase):
    def setUp(self):
        self.requests, self.repo = world()
        self.mail = queue(self.repo)

    def test_general_approves_and_it_is_recorded(self):
        approved = approve(self.repo, self.mail.outbound_id, GENERAL, T1)
        self.assertEqual((approved.status, approved.decided_by, approved.decided_at), (OutboundStatus.APPROVED, "u-general", T1))
        self.assertEqual(self.repo.get(self.mail.outbound_id), approved)

    def test_only_general_can_approve_or_reject(self):
        for role in (Role.ADMIN, Role.MANAGEMENT, Role.SYSTEM):
            with self.subTest(role):
                actor = Actor("x", role)
                with self.assertRaises(OutboundError) as raised:
                    approve(self.repo, self.mail.outbound_id, actor, T1)
                self.assertIn("권한", str(raised.exception))
                with self.assertRaises(OutboundError):
                    reject(self.repo, self.mail.outbound_id, actor, T1, "사유")
        self.assertEqual(self.repo.get(self.mail.outbound_id).status, OutboundStatus.PENDING)

    def test_only_pending_mails_can_be_decided(self):
        approve(self.repo, self.mail.outbound_id, GENERAL, T1)
        with self.assertRaises(OutboundError):
            approve(self.repo, self.mail.outbound_id, GENERAL, T1)
        with self.assertRaises(OutboundError):
            reject(self.repo, self.mail.outbound_id, GENERAL, T1, "늦음")

    def test_reject_needs_a_reason_and_is_final(self):
        for reason in (None, "", "  "):
            with self.assertRaises(OutboundError):
                reject(self.repo, self.mail.outbound_id, GENERAL, T1, reason)
        rejected = reject(self.repo, self.mail.outbound_id, GENERAL, T1, "문구가 부적절")
        self.assertEqual((rejected.status, rejected.reason, rejected.decided_by), (OutboundStatus.REJECTED, "문구가 부적절", "u-general"))
        with self.assertRaises(OutboundError):
            approve(self.repo, self.mail.outbound_id, GENERAL, T1)

    def test_unknown_mail_raises(self):
        with self.assertRaises(KeyError):
            approve(self.repo, "nope", GENERAL, T1)

    def test_stale_decision_is_refused(self):
        stale = self.repo.get(self.mail.outbound_id)
        approved = approve(self.repo, self.mail.outbound_id, GENERAL, T1)
        with self.assertRaises(ConcurrentChangeError):
            self.repo.save(stale, approved)


class SendApprovedTest(unittest.TestCase):
    def setUp(self):
        self.requests, self.repo = world()
        self.mail = queue(self.repo)
        self.sender = FakeSender()

    def send(self, outbound_id=None, sender=None):
        return send_approved(self.repo, self.requests, outbound_id or self.mail.outbound_id,
                             sender=sender or self.sender, at=T1)

    def test_nothing_is_sent_before_approval(self):
        with self.assertRaises(OutboundError) as raised:
            self.send()
        self.assertIn("승인", str(raised.exception))
        self.assertEqual(self.sender.calls, [])
        self.assertEqual(self.repo.get(self.mail.outbound_id).status, OutboundStatus.PENDING)

    def test_rejected_mail_is_never_sent(self):
        reject(self.repo, self.mail.outbound_id, GENERAL, T1, "아님")
        with self.assertRaises(OutboundError):
            self.send()
        self.assertEqual(self.sender.calls, [])

    def test_approved_mail_is_sent_once_and_marks_the_request_waiting_for_an_answer(self):
        approve(self.repo, self.mail.outbound_id, GENERAL, T1)
        sent = self.send()
        self.assertEqual((sent.status, sent.sent_at), (OutboundStatus.SENT, T1))
        self.assertEqual(self.sender.calls, [("buyer@sample.example", "Re: 주문", "질문입니다.")])
        self.assertEqual(self.requests.get("req-1").ai_stage, AiStage.WAITING_FOR_ANSWER)

    def test_a_sent_mail_is_not_sent_again(self):
        approve(self.repo, self.mail.outbound_id, GENERAL, T1)
        self.send()
        with self.assertRaises(OutboundError):
            self.send()
        self.assertEqual(len(self.sender.calls), 1)

    def test_a_reply_does_not_change_the_ai_stage(self):
        reply = queue(self.repo, kind=OutboundKind.REPLY, new_id=lambda: "ob-reply", request_id="req-1")
        approve(self.repo, reply.outbound_id, GENERAL, T1)
        self.send(reply.outbound_id)
        self.assertEqual(self.requests.get("req-1").ai_stage, AiStage.NEEDS_REVIEW)

    def test_send_failure_is_recorded_and_a_retry_can_succeed(self):
        approve(self.repo, self.mail.outbound_id, GENERAL, T1)
        flaky = FakeSender(failures=1)
        failed = self.send(sender=flaky)
        self.assertEqual((failed.status, failed.reason), (OutboundStatus.FAILED, "메일 서버 연결 실패"))
        self.assertEqual(self.requests.get("req-1").ai_stage, AiStage.NEEDS_REVIEW)
        sent = self.send(sender=flaky)
        self.assertEqual(sent.status, OutboundStatus.SENT)
        self.assertEqual(len(flaky.calls), 2)

    def test_unknown_mail_raises(self):
        with self.assertRaises(KeyError):
            self.send("nope")

    def test_whole_flow_sends_nothing_until_a_person_approves(self):
        self.assertEqual(self.sender.calls, [])
        approve(self.repo, self.mail.outbound_id, GENERAL, T1)
        self.assertEqual(self.sender.calls, [])
        self.send()
        self.assertEqual(len(self.sender.calls), 1)


if __name__ == "__main__":
    unittest.main()
