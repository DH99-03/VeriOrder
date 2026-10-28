import json
import unittest

from tests.test_draft_graph import BAD, GOOD, TOPIC, FakeComposer
from vibecoding_project.adapters.memory_outbound_repository import MemoryOutboundRepository
from vibecoding_project.adapters.supabase_chat_draft_service import SupabaseChatDraftService
from vibecoding_project.adapters.supabase_rw import SupabaseRw
from vibecoding_project.domain.outbound import OutboundKind, OutboundStatus

REQUEST_ID = "00000000-0000-4000-8000-000000000001"


class Rows:
    def __init__(self, rows):
        self.rows, self.calls = rows, []

    def __call__(self, method, url, headers, data):
        self.calls.append((method, url, dict(headers), data and json.loads(data)))
        return 200, self.rows


def service(rows, composer, outbound=None):
    fake = Rows(rows)
    client = SupabaseRw("https://x.supabase.co", "sb_publishable_T", user_jwt="USER.JWT", transport=fake)
    return SupabaseChatDraftService(client, outbound or MemoryOutboundRepository(), composer, new_id=lambda: "o-1"), fake


ROW = [{"id": REQUEST_ID, "mail_messages": {"from_address": "buyer@sample.example"}}]


class CreateTest(unittest.TestCase):
    def test_the_draft_is_queued_pending_to_the_sender_and_created_by_the_chatbot(self):
        outbound = MemoryOutboundRepository()
        svc, fake = service(ROW, FakeComposer(GOOD), outbound)
        result = svc.create(REQUEST_ID, TOPIC)
        (mail,) = outbound.all()
        self.assertEqual((mail.status, mail.kind, mail.created_by, mail.to_address, mail.request_id),
                         (OutboundStatus.PENDING, OutboundKind.QUESTION, "chatbot", "buyer@sample.example", REQUEST_ID))
        self.assertEqual((mail.subject, mail.body), (GOOD.subject, GOOD.body))
        self.assertEqual((result.outbound_id, result.subject, result.problems), ("o-1", GOOD.subject, ()))
        self.assertEqual(fake.calls[0][2]["Authorization"], "Bearer USER.JWT")  # 접수 건은 그 사용자의 권한으로 읽는다

    def test_a_request_the_user_cannot_see_creates_nothing_and_never_calls_the_model(self):
        outbound = MemoryOutboundRepository()
        composer = FakeComposer(GOOD)
        svc, _ = service([], composer, outbound)
        with self.assertRaises(KeyError):
            svc.create(REQUEST_ID, TOPIC)
        self.assertEqual((outbound.all(), composer.feedbacks), ([], []))

    def test_remaining_review_problems_are_returned_but_the_draft_text_is_not_marked(self):
        outbound = MemoryOutboundRepository()
        result = service(ROW, FakeComposer(BAD), outbound)[0].create(REQUEST_ID, TOPIC)
        self.assertTrue(result.problems)
        self.assertEqual(outbound.all()[0].body, BAD.body)  # 표시는 챗봇 답에만, 거래처에 나갈 글은 그대로
        self.assertEqual(outbound.all()[0].status, OutboundStatus.PENDING)

    def test_nothing_is_sent(self):
        outbound = MemoryOutboundRepository()
        service(ROW, FakeComposer(GOOD), outbound)[0].create(REQUEST_ID, TOPIC)
        self.assertEqual([m.status for m in outbound.all()], [OutboundStatus.PENDING])
        self.assertFalse(hasattr(SupabaseChatDraftService, "send"))


if __name__ == "__main__":
    unittest.main()
