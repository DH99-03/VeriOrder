import json
import unittest

from tests.live_mail import upload_flow_mail
from tests.live_supabase import ROOT, URL, dev_client_rw, ensure_login, skip_unless_live
from tests.test_draft_graph import GOOD, TOPIC, FakeComposer
from vibecoding_project.adapters.env_file import read_setting
from vibecoding_project.adapters.supabase_chat_draft_service import SupabaseChatDraftService
from vibecoding_project.adapters.supabase_outbound_repository import SupabaseOutboundRepository
from vibecoding_project.adapters.supabase_rw import SupabaseRw


@skip_unless_live
class LiveDraftServiceTest(unittest.TestCase):
    """시험용 DB에서 챗봇 초안 요청이 승인 대기함(pending)에만 올라가는지 본다(초안 작성 모델만 가짜). 초안 줄은 지울 수 없어 남는다."""

    @classmethod
    def setUpClass(cls):
        cls.rest = dev_client_rw()
        cls.general_id, cls.general = ensure_login("live-test-general@example.com", "general")
        cls.other_id, cls.other = ensure_login("live-test-general2@example.com", "general")
        cls.request_id, cls.mail_id = upload_flow_mail(cls.rest, cls.general)
        cls.anon = read_setting("NEXT_PUBLIC_SUPABASE_ANON_KEY", ROOT)

    def service(self, token):
        return SupabaseChatDraftService(SupabaseRw(URL, self.anon, user_jwt=token), SupabaseOutboundRepository(self.rest), FakeComposer(GOOD))

    def test_the_owner_gets_a_pending_draft_to_the_sender_and_nothing_is_sent(self):
        before = len(self.rest.select("outbound_mails", select="id", request_id=f"eq.{self.request_id}", created_by="eq.chatbot"))
        result = self.service(self.general).create(self.request_id, TOPIC)
        rows = self.rest.select("outbound_mails", request_id=f"eq.{self.request_id}", created_by="eq.chatbot")
        self.assertEqual(len(rows), before + 1)
        row = next(r for r in rows if r["id"] == result.outbound_id)
        self.assertEqual((row["status"], row["kind"], row["sent_at"], row["approved_by"], row["subject"], row["body"]),
                         ("pending", "question", None, None, GOOD.subject, GOOD.body))
        sender = self.rest.select("requests", select="mail_messages(from_address)", id=f"eq.{self.request_id}")[0]["mail_messages"]["from_address"]
        self.assertEqual(row["to_address"], sender)

    def test_another_users_request_is_not_visible_and_creates_nothing(self):
        before = len(self.rest.select("outbound_mails", select="id", request_id=f"eq.{self.request_id}"))
        with self.assertRaises(KeyError):
            self.service(self.other).create(self.request_id, TOPIC)
        self.assertEqual(len(self.rest.select("outbound_mails", select="id", request_id=f"eq.{self.request_id}")), before)


if __name__ == "__main__":
    unittest.main()
