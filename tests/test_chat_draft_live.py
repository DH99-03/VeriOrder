import json
import unittest

from tests.live_mail import upload_flow_mail
from tests.live_supabase import ROOT, URL, dev_client_rw, ensure_login, skip_unless_live
from tests.test_draft_graph import GOOD, TOPIC, FakeComposer
from vibecoding_project.adapters.env_file import read_setting
from vibecoding_project.adapters.supabase_chat_draft_service import SupabaseChatDraftService
from vibecoding_project.adapters.supabase_rw import SupabaseRw


@skip_unless_live
class LiveDraftServiceTest(unittest.TestCase):
    """시험용 DB에서 챗봇 초안 요청이 초안 글만 돌려주고 DB에 아무것도 쓰지 않는지 본다(초안 작성 모델만 가짜)."""

    @classmethod
    def setUpClass(cls):
        cls.rest = dev_client_rw()
        cls.general_id, cls.general = ensure_login("live-test-general@example.com", "general")
        cls.other_id, cls.other = ensure_login("live-test-general2@example.com", "general")
        cls.request_id, cls.mail_id = upload_flow_mail(cls.rest, cls.general)
        cls.anon = read_setting("NEXT_PUBLIC_SUPABASE_ANON_KEY", ROOT)

    def service(self, token):
        return SupabaseChatDraftService(SupabaseRw(URL, self.anon, user_jwt=token), FakeComposer(GOOD))

    def count_mails(self):
        return len(self.rest.select("outbound_mails", select="id", request_id=f"eq.{self.request_id}"))

    def test_the_owner_gets_the_draft_text_and_nothing_is_written(self):
        before = self.count_mails()
        result = self.service(self.general).create(self.request_id, TOPIC)
        self.assertEqual((result.request_id, result.subject, result.body), (self.request_id, GOOD.subject, GOOD.body))
        self.assertEqual(self.count_mails(), before)  # 저장은 담당자가 "저장"을 눌렀을 때 /api/outbound_save가 한다

    def test_another_users_request_is_not_visible_and_creates_nothing(self):
        before = self.count_mails()
        with self.assertRaises(KeyError):
            self.service(self.other).create(self.request_id, TOPIC)
        self.assertEqual(self.count_mails(), before)


if __name__ == "__main__":
    unittest.main()
