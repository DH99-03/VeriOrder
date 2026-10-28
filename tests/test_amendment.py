import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from email.message import EmailMessage
from itertools import count
from pathlib import Path

from vibecoding_project.adapters.attachment_reader import read_attachment
from vibecoding_project.adapters.catalog_json import load_catalog
from vibecoding_project.adapters.eml_parser import parse_eml
from vibecoding_project.adapters.memory_order_repository import MemoryOrderRepository
from vibecoding_project.adapters.memory_request_repository import MemoryRequestRepository
from vibecoding_project.domain.amendment import Verdict, judge_incoming
from vibecoding_project.domain.extraction_json import order_from_dict
from vibecoding_project.domain.intake import receive_mail
from vibecoding_project.domain.normalize import normalize_order
from vibecoding_project.domain.orders import OrderHeader, OrderItem, amend_order, register_order
from vibecoding_project.domain.pipeline import process_mail
from vibecoding_project.domain.request import RequestStatus
from vibecoding_project.domain.request_flow import change_status
from vibecoding_project.domain.roles import Actor, Role

D = Decimal
ROOT = Path(__file__).resolve().parents[1] / "fixtures"
CATALOG = load_catalog(ROOT / "catalog" / "products.json", ROOT / "catalog" / "customers.json")
NOW = datetime(2026, 5, 11, 9, 30, tzinfo=timezone.utc)
GENERAL = Actor("u-general", Role.GENERAL)


def field(value="", source="", ambiguous=False):
    return {"value": value, "source": source, "ambiguous": ambiguous}


def line(name, qty, unit, price, source):
    return {"product_name": field(name, source), "quantity": field(qty, source),
            "unit": field(unit, source), "unit_price": field(price, source) if price else field()}


def answer(po="PO-2026-0511", lines=(), ship_to=None, date_text=None, currency=None, source="S1"):
    return {"po_number": field(po, source) if po else field(),
            "ship_to": field(ship_to, source) if ship_to else field(),
            "desired_date": field(date_text, source) if date_text else field(),
            "currency": field(currency, source) if currency else field(),
            "lines": list(lines)}


ORIGINAL = answer(ship_to="서울 본점", date_text="2026-05-14", currency="원", source="S4", lines=[
    line("양파", "2", "박스", "1,200원", "S5"), line("대파", "1", "박스", "2,500원", "S6")])
REVISED = answer(source="S1", lines=[line("양파", "3", "박스", None, "S2")])


class FakeModel:
    def __init__(self, data):
        self.data = data

    def extract(self, sources):
        return self.data


def read(name):
    return (ROOT / "mail" / name).read_bytes()


def eml(message_id, sender="purchase@sample-restaurant.example", in_reply_to=None, subject="주문", body="본문입니다."):
    m = EmailMessage()
    m["From"], m["Message-ID"], m["Subject"] = sender, f"<{message_id}>", subject
    if in_reply_to:
        m["In-Reply-To"] = f"<{in_reply_to}>"
    m.set_content(body)
    return m.as_bytes()


class World:
    def __init__(self):
        self.requests, self.orders = MemoryRequestRepository(), MemoryOrderRepository()
        self.ids = count(1)

    def receive(self, raw, data, now=NOW):
        request = receive_mail(raw, self.requests, now=now, new_id=lambda: f"req-{next(self.ids)}", parse=parse_eml, owner_id="u-owner").request
        process_mail(request.request_id, self.requests, parse=parse_eml, read_attachment=read_attachment,
                     model=FakeModel(data), model_name="fake", now=now)
        return request

    def judge(self, request, raw):
        mail = parse_eml(raw)
        record = [r for r in self.requests.extractions(request.request_id) if r.status == "ok"][-1]
        normalized = normalize_order(order_from_dict(record.raw_json))
        return judge_incoming(self.requests, self.orders, new_request=request, mail=mail,
                              new_order=normalized, products=CATALOG.products)


class JudgeIncomingTest(unittest.TestCase):
    def setUp(self):
        self.w = World()
        self.original = self.w.receive(read("order_normal.eml"), ORIGINAL)

    def test_reply_header_links_an_amendment_with_before_and_after(self):
        raw = read("order_revised.eml")
        revised = self.w.receive(raw, REVISED, NOW + timedelta(hours=5))
        result = self.w.judge(revised, raw)
        self.assertEqual((result.verdict, result.target_request_id, result.via), (Verdict.AMENDMENT, self.original.request_id, "reply"))
        self.assertEqual([(c.key, c.field, c.before, c.after) for c in result.changes], [("P001", "quantity", "2", "3")])
        self.assertEqual(result.similarity, D("1"))
        self.assertTrue(result.comparable)

    def test_lines_the_revision_does_not_mention_stay_untouched(self):
        raw = read("order_revised.eml")
        result = self.w.judge(self.w.receive(raw, REVISED), raw)
        self.assertNotIn("P002", {c.key for c in result.changes})

    def test_identical_resend_with_a_new_message_id_is_a_duplicate(self):
        raw = read("order_normal.eml").replace(b"order-normal-0001", b"order-resend-0002")
        resend = self.w.receive(raw, ORIGINAL)
        result = self.w.judge(resend, raw)
        self.assertEqual((result.verdict, result.target_request_id, result.via), (Verdict.DUPLICATE, self.original.request_id, "po_number"))
        self.assertEqual(result.changes, ())

    def test_same_po_number_from_another_sender_is_not_linked(self):
        raw = eml("other-1", sender="someone@other.example")
        other = self.w.receive(raw, ORIGINAL)
        result = self.w.judge(other, raw)
        self.assertEqual((result.verdict, result.target_request_id), (Verdict.NEW, None))

    def test_reply_to_an_unknown_mail_stays_new_and_says_why(self):
        raw = eml("re-1", in_reply_to="gone@sample-restaurant.example", subject="Re: 주문", body="수량을 바꿉니다.")
        request = self.w.receive(raw, answer(po=None, lines=[line("양파", "3", "박스", None, "S1")]))
        result = self.w.judge(request, raw)
        self.assertEqual(result.verdict, Verdict.NEW)
        text = " ".join(result.reasons)
        self.assertIn("신규", text)
        self.assertIn("회신", text)

    def test_reply_to_a_rejected_request_is_not_linked(self):
        change_status(self.w.requests, self.original.request_id, RequestStatus.REJECTED, actor=GENERAL, at=NOW, reason="오류")
        raw = read("order_revised.eml")
        result = self.w.judge(self.w.receive(raw, REVISED), raw)
        self.assertEqual((result.verdict, result.target_request_id), (Verdict.NEW, None))
        self.assertIn("반려", " ".join(result.reasons))

    def test_reply_header_wins_over_a_different_po_number_match(self):
        other_raw = eml("other-po", subject="다른 주문")
        other = self.w.receive(other_raw, answer(po="PO-OTHER", lines=[line("대파", "1", "박스", None, "S1")]))
        raw = eml("rev-2", in_reply_to="order-normal-0001@sample-restaurant.example", subject="Re: 주문")
        request = self.w.receive(raw, answer(po="PO-OTHER", lines=[line("양파", "3", "박스", None, "S1")]))
        result = self.w.judge(request, raw)
        self.assertEqual((result.target_request_id, result.via), (self.original.request_id, "reply"))
        self.assertNotEqual(result.target_request_id, other.request_id)

    def test_latest_request_wins_when_several_share_a_po_number(self):
        second_raw = read("order_normal.eml").replace(b"order-normal-0001", b"order-second-0002")
        second = self.w.receive(second_raw, ORIGINAL, NOW + timedelta(hours=1))
        third_raw = read("order_normal.eml").replace(b"order-normal-0001", b"order-third-0003")
        third = self.w.receive(third_raw, ORIGINAL, NOW + timedelta(hours=2))
        result = self.w.judge(third, third_raw)
        self.assertEqual(result.target_request_id, second.request_id)

    def test_target_without_any_extraction_cannot_be_compared(self):
        bare = World()
        first = receive_mail(read("order_normal.eml"), bare.requests, now=NOW, new_id=lambda: "req-0", parse=parse_eml, owner_id="u-owner").request
        raw = read("order_revised.eml")
        revised = bare.receive(raw, REVISED)
        result = bare.judge(revised, raw)
        self.assertEqual((result.verdict, result.target_request_id, result.comparable), (Verdict.AMENDMENT, first.request_id, False))
        self.assertIn("비교하지 못", " ".join(result.reasons))

    def test_similarity_counts_shared_products_and_new_ones_are_added(self):
        raw = eml("rev-3", in_reply_to="order-normal-0001@sample-restaurant.example", subject="Re: 주문")
        request = self.w.receive(raw, answer(lines=[line("양파", "2", "박스", None, "S1"), line("감자", "5", "kg", None, "S1")]))
        result = self.w.judge(request, raw)
        self.assertEqual(result.similarity, D("0.5"))
        self.assertIn(("P003", "added"), {(c.key, c.kind) for c in result.changes})

    def test_same_input_gives_same_judgement(self):
        raw = read("order_revised.eml")
        revised = self.w.receive(raw, REVISED)
        self.assertEqual(self.w.judge(revised, raw), self.w.judge(revised, raw))


class RegisteredOrderBaselineTest(unittest.TestCase):
    def setUp(self):
        self.w = World()
        self.original = self.w.receive(read("order_normal.eml"), ORIGINAL)
        header = OrderHeader("PO-2026-0511", "서울 본점", date(2026, 5, 14), "KRW")
        self.item = OrderItem("P001", D("2"), "박스", D("40"), D("1200"))
        self.order = register_order(
            self.w.orders, request_id=self.original.request_id, customer_id="C001", header=header,
            items=(self.item,), idempotency_key="k1", at=NOW, new_order_id=lambda: "o-1", new_order_number=lambda: "SO-001",
        ).order
        self.header = header

    def test_registered_order_is_the_baseline(self):
        raw = read("order_revised.eml")
        result = self.w.judge(self.w.receive(raw, REVISED), raw)
        self.assertEqual(result.verdict, Verdict.AMENDMENT)
        self.assertEqual([(c.field, c.before, c.after) for c in result.changes], [("quantity", "2", "3")])

    def test_after_the_amendment_is_applied_the_same_mail_is_a_duplicate(self):
        amend_order(self.w.orders, self.order.order_id, items=(OrderItem("P001", D("3"), "박스", D("60"), D("1200")),),
                    header=self.header, from_request_id="req-x", at=NOW)
        raw = read("order_revised.eml")
        result = self.w.judge(self.w.receive(raw, REVISED), raw)
        self.assertEqual(result.verdict, Verdict.DUPLICATE)


if __name__ == "__main__":
    unittest.main()
