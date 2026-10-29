import json
import unittest
from datetime import datetime, timezone
from itertools import count

from tests.test_entrypoints import UID, request
from vibecoding_project.adapters.memory_outbound_repository import MemoryOutboundRepository
from vibecoding_project.adapters.gmail_source import GmailError
from vibecoding_project.domain.outbound import MailSendError, OutboundKind, OutboundMail, OutboundStatus
from vibecoding_project.domain.request import AiStage
from vibecoding_project.domain.roles import Role
from vibecoding_project.entrypoints.auth import AuthError, Caller
from vibecoding_project.entrypoints.http import dispatch
from vibecoding_project.entrypoints.outbound import OutboundDependencies, decide_outbound, save_outbound

NOW = datetime(2026, 10, 29, 9, 0, tzinfo=timezone.utc)
REQUEST_ID, OTHER_REQUEST = "req-1", "req-other"


def authenticate_as(role):
    def authenticate(header):
        if header != "Bearer GOOD":
            raise AuthError(401, "로그인이 필요합니다")
        return Caller(UID, role, "GOOD")

    return authenticate


class FakeSender:
    def __init__(self, error=None):
        self.error, self.sent = error, []

    def send(self, to_address, subject, body):
        if self.error:
            raise self.error
        self.sent.append((to_address, subject, body))


class FakeRequests:
    def __init__(self):
        self.stages = []

    def update_ai_stage(self, request_id, stage):
        self.stages.append((request_id, stage))


class Setup:
    def __init__(self, role=Role.GENERAL, sender=None, sender_error=None):
        self.sender, self.requests = sender, FakeRequests()

        def sender_for(caller):
            if sender_error:
                raise sender_error
            return self.sender

        self.repo, self.ids = MemoryOutboundRepository(), count(1)
        mine = OutboundMail("o-0", REQUEST_ID, OutboundKind.QUESTION, "buyer@sample.example", "원래 제목", "원래 본문", "chatbot", OutboundStatus.PENDING)
        theirs = OutboundMail("o-x", OTHER_REQUEST, OutboundKind.QUESTION, "other@sample.example", "남의 제목", "남의 본문", "chatbot", OutboundStatus.PENDING)
        self.repo.add(mine)
        self.repo.add(theirs)
        self.deps = OutboundDependencies(
            authenticate_as(role), self.repo,
            sender_address_of=lambda caller, request_id: "buyer@sample.example" if request_id == REQUEST_ID else None,
            owns_mail=lambda caller, outbound_id: outbound_id == "o-0",
            now=lambda: NOW, new_id=lambda: f"o-new-{next(self.ids)}", sender_for=sender_for, requests=self.requests)

    def call(self, handler, payload, header="Bearer GOOD", method="POST"):
        headers = {"Authorization": header} if header else {}
        response = dispatch(lambda r: handler(r, self.deps), request(method, headers, json.dumps(payload).encode()))
        return response.status, response.body

    def save(self, **fields):
        return self.call(save_outbound, {"request_id": REQUEST_ID, "subject": "제목", "body": "본문", **fields})

    def decide(self, action="send", outbound_id="o-0", **fields):
        return self.call(decide_outbound, {"outbound_id": outbound_id, "action": action, **fields})


class SaveTest(unittest.TestCase):
    def test_saving_queues_a_pending_question_to_the_sender_created_by_the_chatbot(self):
        setup = Setup()
        status, body = setup.save(subject="양파 수량 확인", body="수량을 알려 주세요.")
        self.assertEqual(status, 200)
        mail = setup.repo.get(body["outbound"]["id"])
        self.assertEqual((mail.status, mail.kind, mail.created_by, mail.to_address, mail.subject, mail.request_id),
                         (OutboundStatus.PENDING, OutboundKind.QUESTION, "chatbot", "buyer@sample.example", "양파 수량 확인", REQUEST_ID))

    def test_who_wrote_it_is_recorded_chatbot_by_default_and_the_caller_for_a_person(self):
        setup = Setup()
        self.assertEqual(setup.repo.get(setup.save()[1]["outbound"]["id"]).created_by, "chatbot")
        self.assertEqual(setup.repo.get(setup.save(created_by="chatbot")[1]["outbound"]["id"]).created_by, "chatbot")
        self.assertEqual(setup.repo.get(setup.save(created_by="person")[1]["outbound"]["id"]).created_by, UID)
        self.assertEqual(setup.save(created_by="ai")[0], 400)
        self.assertEqual(setup.save(created_by=3)[0], 400)

    def test_a_request_that_is_not_mine_is_not_found_and_nothing_is_saved(self):
        setup = Setup()
        status, _ = setup.save(request_id=OTHER_REQUEST)
        self.assertEqual((status, len(setup.repo.all())), (404, 2))

    def test_empty_or_too_long_text_and_wrong_types_are_refused(self):
        setup = Setup()
        for fields in ({"subject": ""}, {"body": "  "}, {"subject": "가" * 201}, {"body": "가" * 5001}, {"body": 5}, {"request_id": None}):
            self.assertEqual(setup.save(**fields)[0], 400, fields)
        self.assertEqual(len(setup.repo.all()), 2)

    def test_login_role_and_method_are_checked(self):
        self.assertEqual(Setup().call(save_outbound, {}, header=None)[0], 401)
        self.assertEqual(Setup(Role.ADMIN).save()[0], 403)
        self.assertEqual(Setup().call(save_outbound, {}, method="GET")[0], 405)


class DecideTest(unittest.TestCase):
    def test_send_approves_and_the_last_edit_of_subject_and_body_is_kept(self):
        setup = Setup()
        status, body = setup.decide("send", subject="다듬은 제목", body="다듬은 본문")
        mail = setup.repo.get("o-0")
        self.assertEqual((status, body["outbound"]["status"]), (200, "approved"))
        self.assertEqual((mail.status, mail.subject, mail.body, mail.decided_by, mail.decided_at), (OutboundStatus.APPROVED, "다듬은 제목", "다듬은 본문", UID, NOW))

    def test_send_without_edits_keeps_the_text_and_an_empty_edit_is_refused(self):
        setup = Setup()
        self.assertEqual(setup.decide("send", body="  ")[0], 400)
        self.assertEqual(setup.repo.get("o-0").status, OutboundStatus.PENDING)
        self.assertEqual(setup.decide("send")[0], 200)
        self.assertEqual((setup.repo.get("o-0").subject, setup.repo.get("o-0").body), ("원래 제목", "원래 본문"))

    def test_reject_needs_a_reason_and_keeps_it(self):
        setup = Setup()
        self.assertEqual(setup.decide("reject")[0], 400)
        self.assertEqual(setup.decide("reject", reason="  ")[0], 400)
        status, _ = setup.decide("reject", reason="내용이 맞지 않아요")
        self.assertEqual((status, setup.repo.get("o-0").status, setup.repo.get("o-0").reason), (200, OutboundStatus.REJECTED, "내용이 맞지 않아요"))

    def test_someone_elses_mail_is_not_found_and_untouched(self):
        setup = Setup()
        self.assertEqual(setup.decide("send", outbound_id="o-x")[0], 404)
        self.assertEqual(setup.decide("send", outbound_id="missing")[0], 404)
        self.assertEqual(setup.repo.get("o-x").status, OutboundStatus.PENDING)

    def test_an_already_decided_mail_cannot_be_decided_again(self):
        setup = Setup()
        self.assertEqual(setup.decide("send")[0], 200)
        self.assertEqual(setup.decide("send")[0], 409)
        self.assertEqual(setup.decide("reject", reason="늦었어요")[0], 409)
        self.assertEqual(setup.repo.get("o-0").status, OutboundStatus.APPROVED)

    def test_bad_action_login_role_and_method_are_checked(self):
        self.assertEqual(Setup().decide("delete")[0], 400)
        self.assertEqual(Setup().call(decide_outbound, {}, header=None)[0], 401)
        self.assertEqual(Setup(Role.MANAGEMENT).decide()[0], 403)
        self.assertEqual(Setup().call(decide_outbound, {}, method="GET")[0], 405)


class SendTest(unittest.TestCase):
    """실제 발송을 켠 경우(발송 스위치가 켜져 sender_for가 보내는 부품을 줌). 꺼져 있으면 위 DecideTest처럼 상태만 바뀐다."""

    def test_send_approves_then_sends_the_last_edited_text_once_and_waits_for_the_answer(self):
        sender = FakeSender()
        setup = Setup(sender=sender)
        status, body = setup.decide("send", subject="다듬은 제목", body="다듬은 본문")
        mail = setup.repo.get("o-0")
        self.assertEqual((status, body["outbound"]["status"]), (200, "sent"))
        self.assertEqual((mail.status, mail.sent_at, mail.decided_by), (OutboundStatus.SENT, NOW, UID))
        self.assertEqual(sender.sent, [("buyer@sample.example", "다듬은 제목", "다듬은 본문")])
        self.assertEqual(setup.requests.stages, [(REQUEST_ID, AiStage.WAITING_FOR_ANSWER)])

    def test_a_failed_send_is_kept_with_its_reason_and_can_be_retried(self):
        setup = Setup(sender=FakeSender(error=MailSendError("Gmail이 거부했습니다. 설정에서 다시 연결해 주세요.")))
        status, body = setup.decide("send")
        self.assertEqual((status, body["outbound"]["status"]), (200, "failed"))
        self.assertIn("다시 연결", body["outbound"]["reason"])
        self.assertEqual(setup.requests.stages, [])
        setup.sender = FakeSender()
        status, body = setup.decide("send")  # 실패한 메일은 다시 누르면 승인은 건너뛰고 보내기만 다시 한다
        self.assertEqual((status, body["outbound"]["status"]), (200, "sent"))
        self.assertEqual(len(setup.sender.sent), 1)

    def test_without_a_gmail_connection_nothing_changes_and_the_user_is_told_to_connect(self):
        setup = Setup(sender_error=GmailError("연결된 Gmail이 없습니다."))
        status, body = setup.decide("send")
        self.assertEqual(status, 412)
        self.assertIn("Gmail", body["error"])
        self.assertEqual(setup.repo.get("o-0").status, OutboundStatus.PENDING)  # 보낼 수 없는데 승인만 되어 버리지 않는다

    def test_a_sent_mail_cannot_be_sent_or_rejected_again(self):
        sender = FakeSender()
        setup = Setup(sender=sender)
        self.assertEqual(setup.decide("send")[0], 200)
        self.assertEqual(setup.decide("send")[0], 409)
        self.assertEqual(setup.decide("reject", reason="늦었어요")[0], 409)
        self.assertEqual(len(sender.sent), 1)  # 두 번 눌러도 한 번만 나간다

    def test_a_mail_approved_while_sending_was_off_can_be_sent_once_it_is_on(self):
        setup = Setup()
        self.assertEqual(setup.decide("send")[1]["outbound"]["status"], "approved")
        setup.sender = FakeSender()
        status, body = setup.decide("send")
        self.assertEqual((status, body["outbound"]["status"]), (200, "sent"))

    def test_someone_elses_mail_is_never_sent(self):
        sender = FakeSender()
        setup = Setup(sender=sender)
        self.assertEqual(setup.decide("send", outbound_id="o-x")[0], 404)
        self.assertEqual(sender.sent, [])


if __name__ == "__main__":
    unittest.main()
