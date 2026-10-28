import unittest
from decimal import Decimal

from tests.live_mail import upload_flow_mail
from tests.live_supabase import URL, dev_client_rw, ensure_login, skip_unless_live
from tests.test_chat_graph import FakeClassifier
from vibecoding_project.adapters.env_file import read_setting
from vibecoding_project.adapters.graphs.chat_graph import ChatGraph
from vibecoding_project.adapters.supabase_agreement_reader import SupabaseAgreementReader
from vibecoding_project.adapters.supabase_catalog import load_catalog_from_db
from vibecoding_project.adapters.supabase_rw import SupabaseRw
from vibecoding_project.domain.chat import AgreementKind, ChatIntent, Classification
from tests.live_supabase import ROOT

ANON = lambda: read_setting("NEXT_PUBLIC_SUPABASE_ANON_KEY", ROOT)  # noqa: E731


def as_user(token) -> SupabaseRw:
    return SupabaseRw(URL, ANON(), user_jwt=token)


@skip_unless_live
class LiveReaderTest(unittest.TestCase):
    """시험용 DB에서 사용자 토큰으로 합의를 읽는다. 본인이 기록한 것만 보여야 한다(행 단위 권한)."""

    @classmethod
    def setUpClass(cls):
        cls.rest = dev_client_rw()
        cls.general_id, cls.general = ensure_login("live-test-general@example.com", "general")
        cls.other_id, cls.other = ensure_login("live-test-general2@example.com", "general")
        cls.admin_id, cls.admin = ensure_login("live-test-admin@example.com", "admin")
        cls.catalog = load_catalog_from_db(cls.rest)
        cls.customer, cls.product = cls.catalog.customers[0], cls.catalog.products[0]
        cls.request_id, cls.mail_id = upload_flow_mail(cls.rest, cls.general)

    def save(self, kind, number=None, day=None, product=True, summary="시험 합의"):
        return as_user(self.general).rpc("record_agreement", {
            "p_customer_id": self.customer.id, "p_product_id": self.product.id if product else None, "p_kind": kind,
            "p_value_number": number, "p_value_date": day, "p_unit": "kg", "p_currency": "KRW", "p_summary": summary,
            "p_effective_from": None, "p_source_mail_id": self.mail_id, "p_request_id": self.request_id, "p_evidence": {}})

    def test_reader_returns_the_current_and_superseded_values_of_the_user_only(self):
        self.save("unit_price", "1300", summary="시험 1300")
        self.save("unit_price", "1400", summary="시험 1400")
        args = (self.customer.id, self.product.id, AgreementKind.UNIT_PRICE)
        mine = SupabaseAgreementReader(as_user(self.general))
        current = mine.current(*args)
        self.assertEqual((current.value_number, current.state, current.source_mail_id), (Decimal("1400"), "current", self.mail_id))
        self.assertIn(Decimal("1300"), [f.value_number for f in mine.superseded(*args)])
        self.assertTrue(all(f.state == "superseded" for f in mine.superseded(*args)))
        for token in (self.other, self.admin):  # 다른 일반 사용자와 관리자에게는 보이지 않는다
            theirs = SupabaseAgreementReader(as_user(token))
            self.assertIsNone(theirs.current(*args))
            self.assertEqual(theirs.superseded(*args), ())

    def test_delivery_date_without_a_product_is_read_by_the_null_filter(self):
        self.save("delivery_date", day="2026-11-30", product=False, summary="납기 11/30")
        found = SupabaseAgreementReader(as_user(self.general)).current(self.customer.id, None, AgreementKind.DELIVERY_DATE)
        self.assertEqual(found.value_date.isoformat(), "2026-11-30")
        self.assertIsNone(found.product_id)

    def test_the_chat_graph_answers_from_the_real_db_for_the_owner_and_not_for_others(self):
        self.save("unit_price", "1500", summary="시험 1500")
        ask = f"{self.customer.name} {self.product.name} 지금 단가 얼마야?"
        table = {ask: Classification(ChatIntent.CURRENT_VALUE, self.customer.name, self.product.name, AgreementKind.UNIT_PRICE)}
        mine = ChatGraph(FakeClassifier(table), SupabaseAgreementReader(as_user(self.general)), self.catalog).ask(ask)
        self.assertIn("1,500원", mine.answer.text)
        self.assertEqual([(s.kind, s.id) for s in mine.answer.sources], [("mail", self.mail_id)])
        others = ChatGraph(FakeClassifier(table), SupabaseAgreementReader(as_user(self.other)), self.catalog).ask(ask)
        self.assertIn("확인할 수 없음", others.answer.text)
        self.assertNotIn("1,500", others.answer.text)


if __name__ == "__main__":
    unittest.main()
