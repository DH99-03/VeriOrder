import json
import unittest

from tests.test_draft_graph import BAD, GOOD, TOPIC, FakeComposer
from vibecoding_project.adapters.supabase_chat_draft_service import SupabaseChatDraftService
from vibecoding_project.adapters.supabase_rw import SupabaseRw

REQUEST_ID = "00000000-0000-4000-8000-000000000001"


class Rows:
    def __init__(self, rows):
        self.rows, self.calls = rows, []

    def __call__(self, method, url, headers, data):
        self.calls.append((method, url, dict(headers), data and json.loads(data)))
        return 200, self.rows


def service(rows, composer):
    fake = Rows(rows)
    client = SupabaseRw("https://x.supabase.co", "sb_publishable_T", user_jwt="USER.JWT", transport=fake)
    return SupabaseChatDraftService(client, composer), fake


ROW = [{"id": REQUEST_ID}]


class CreateTest(unittest.TestCase):
    def test_the_draft_text_is_returned_and_nothing_is_written_to_the_database(self):
        svc, fake = service(ROW, FakeComposer(GOOD))
        result = svc.create(REQUEST_ID, TOPIC)
        self.assertEqual((result.request_id, result.subject, result.body, result.problems), (REQUEST_ID, GOOD.subject, GOOD.body, ()))
        self.assertEqual([call[0] for call in fake.calls], ["GET"])  # 저장은 담당자가 "저장"을 눌렀을 때 /api/outbound_save가 한다
        self.assertEqual(fake.calls[0][2]["Authorization"], "Bearer USER.JWT")  # 접수 건은 그 사용자의 권한으로 읽는다

    def test_a_request_the_user_cannot_see_never_calls_the_model(self):
        composer = FakeComposer(GOOD)
        svc, _ = service([], composer)
        with self.assertRaises(KeyError):
            svc.create(REQUEST_ID, TOPIC)
        self.assertEqual(composer.feedbacks, [])

    def test_remaining_review_problems_are_returned_but_the_draft_text_is_not_marked(self):
        result = service(ROW, FakeComposer(BAD))[0].create(REQUEST_ID, TOPIC)
        self.assertTrue(result.problems)
        self.assertEqual(result.body, BAD.body)  # 표시는 챗봇 답에만, 거래처에 나갈 글은 그대로

    def test_the_service_cannot_send_or_save(self):
        for name in ("send", "save", "add"):
            self.assertFalse(hasattr(SupabaseChatDraftService, name))


if __name__ == "__main__":
    unittest.main()
