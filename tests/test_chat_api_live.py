import json
import unittest

from tests.live_mail import upload_flow_mail
from tests.live_supabase import ROOT, URL, dev_client_rw, ensure_login, skip_unless_live
from tests.test_chat_graph import FakeClassifier
from vibecoding_project.adapters.env_file import read_setting
from vibecoding_project.adapters.graphs.chat_graph import ChatGraph
from vibecoding_project.adapters.supabase_agreement_reader import SupabaseAgreementReader
from vibecoding_project.adapters.supabase_catalog import load_catalog_from_db
from vibecoding_project.adapters.supabase_rw import SupabaseRw
from vibecoding_project.domain.chat import AgreementKind, ChatIntent, Classification
from vibecoding_project.entrypoints.auth import authenticate
from vibecoding_project.entrypoints.chat import ChatDependencies, chat
from vibecoding_project.entrypoints.http import HttpRequest, dispatch


def anon():
    return read_setting("NEXT_PUBLIC_SUPABASE_ANON_KEY", ROOT)


@skip_unless_live
class LiveChatApiTest(unittest.TestCase):
    """시험용 DB에서 로그인 토큰으로 /api/chat을 끝까지 부른다(분류기만 가짜: 키가 아직 없다)."""

    @classmethod
    def setUpClass(cls):
        cls.rest = dev_client_rw()
        cls.general_id, cls.general = ensure_login("live-test-general@example.com", "general")
        cls.other_id, cls.other = ensure_login("live-test-general2@example.com", "general")
        cls.admin_id, cls.admin = ensure_login("live-test-admin@example.com", "admin")
        cls.catalog = load_catalog_from_db(cls.rest)
        cls.customer, cls.product = cls.catalog.customers[0], cls.catalog.products[0]
        cls.request_id, cls.mail_id = upload_flow_mail(cls.rest, cls.general)
        SupabaseRw(URL, anon(), user_jwt=cls.general).rpc("record_agreement", {
            "p_customer_id": cls.customer.id, "p_product_id": cls.product.id, "p_kind": "unit_price", "p_value_number": "1777",
            "p_value_date": None, "p_unit": "kg", "p_currency": "KRW", "p_summary": "챗봇 시험 합의", "p_effective_from": None,
            "p_source_mail_id": cls.mail_id, "p_request_id": cls.request_id, "p_evidence": {}})
        ask = f"{cls.customer.name} {cls.product.name} 지금 단가 얼마야?"
        cls.ask = ask
        table = {ask: Classification(ChatIntent.CURRENT_VALUE, cls.customer.name, cls.product.name, AgreementKind.UNIT_PRICE),
                 "주문 등록해줘": Classification(ChatIntent.ACTION_REQUEST)}
        cls.deps = ChatDependencies(
            lambda header: authenticate(header, url=URL, anon_key=anon(), rest=cls.rest),
            lambda caller: ChatGraph(FakeClassifier(table), SupabaseAgreementReader(SupabaseRw(URL, anon(), user_jwt=caller.token)), cls.catalog),
            test_data=True)

    def post(self, token, question):
        body = json.dumps({"question": question}).encode()
        return dispatch(lambda r: chat(r, self.deps), HttpRequest("POST", {"authorization": f"Bearer {token}"}, body, lambda n: None))

    def test_the_owner_gets_the_stored_value_and_the_source_mail(self):
        response = self.post(self.general, self.ask)
        self.assertEqual(response.status, 200, response.body)
        self.assertIn("1,777원", response.body["answer"])
        self.assertEqual([(s["kind"], s["id"]) for s in response.body["sources"]], [("mail", self.mail_id)])
        self.assertTrue(response.body["test_data"])

    def test_another_general_user_gets_not_found_and_the_admin_is_refused(self):
        other = self.post(self.other, self.ask)
        self.assertEqual(other.status, 200)
        self.assertIn("확인할 수 없음", other.body["answer"])
        self.assertNotIn("1,777", json.dumps(other.body, ensure_ascii=False))
        self.assertEqual(self.post(self.admin, self.ask).status, 403)
        self.assertEqual(self.post("not-a-token", self.ask).status, 401)

    def test_an_order_is_refused_and_nothing_changes(self):
        before = len(self.rest.select("agreements", select="id"))
        orders_before = len(self.rest.select("orders", select="id"))
        response = self.post(self.general, "주문 등록해줘")
        self.assertEqual((response.status, response.body["refused"]), (200, True))
        self.assertEqual((len(self.rest.select("agreements", select="id")), len(self.rest.select("orders", select="id"))), (before, orders_before))


if __name__ == "__main__":
    unittest.main()
