import unittest

from vibecoding_project.domain.extraction import SourceRef
from vibecoding_project.domain.mail import ParsedMail
from vibecoding_project.domain.order_extraction import (
    ModelUnavailableError,
    extract_order,
    extract_order_checked,
)
from vibecoding_project.domain.source_text import TextChunk

BODY = "안녕하세요.\n발주번호는 PO-1입니다.\n양파 50kg 2박스, 단가 1,200원/kg 입니다."


def make_mail(body: str = BODY) -> ParsedMail:
    return ParsedMail(
        message_id="m1@sample.example",
        sender_address="buyer@sample.example",
        subject="주문",
        body_text=body,
        in_reply_to=None,
        attachments=(),
    )


def field(value: str, source: str = "", ambiguous: bool = False) -> dict:
    return {"value": value, "source": source, "ambiguous": ambiguous}


GOOD_ANSWER = {
    "po_number": field("PO-1", "S2"),
    "ship_to": field(""),
    "desired_date": field(""),
    "currency": field("KRW", "S3"),
    "lines": [
        {
            "product_name": field("양파", "S3"),
            "quantity": field("50", "S3"),
            "unit": field("kg", "S3"),
            "unit_price": field("1,200", "S3"),
        }
    ],
}


class FakeModel:
    def __init__(self, answer=None, error=None):
        self.answer, self.error, self.seen_sources = answer, error, None

    def extract(self, sources):
        self.seen_sources = sources
        if self.error:
            raise self.error
        return self.answer


class ExtractOrderTest(unittest.TestCase):
    def test_maps_values_with_their_source_locations(self):
        order = extract_order(make_mail(), [], FakeModel(GOOD_ANSWER))
        self.assertEqual(order.po_number.value, "PO-1")
        self.assertEqual(order.po_number.source, SourceRef("body", "2번째 문장"))
        self.assertFalse(order.po_number.needs_review)
        self.assertEqual(order.lines[0].product_name.value, "양파")
        self.assertEqual(order.lines[0].unit_price.value, "1,200")

    def test_sender_comes_from_header_not_from_model(self):
        order = extract_order(make_mail(), [], FakeModel(GOOD_ANSWER))
        self.assertEqual(order.sender_address.value, "buyer@sample.example")
        self.assertEqual(order.sender_address.source, SourceRef("header", "From"))

    def test_empty_value_needs_review(self):
        order = extract_order(make_mail(), [], FakeModel(GOOD_ANSWER))
        self.assertIsNone(order.ship_to.value)
        self.assertTrue(order.ship_to.needs_review)

    def test_unknown_source_id_marks_value_ambiguous_without_source(self):
        answer = {**GOOD_ANSWER, "po_number": field("PO-1", "S99")}
        order = extract_order(make_mail(), [], FakeModel(answer))
        self.assertEqual(order.po_number.value, "PO-1")
        self.assertIsNone(order.po_number.source)
        self.assertTrue(order.po_number.needs_review)

    def test_model_flag_ambiguous_is_kept(self):
        answer = {**GOOD_ANSWER, "currency": field("KRW", "S3", ambiguous=True)}
        order = extract_order(make_mail(), [], FakeModel(answer))
        self.assertTrue(order.currency.needs_review)

    def test_model_failure_returns_empty_order_needing_review(self):
        order = extract_order(make_mail(), [], FakeModel(error=ModelUnavailableError("시간 초과")))
        self.assertEqual(order.lines, ())
        for item in (order.po_number, order.ship_to, order.desired_date, order.currency):
            self.assertTrue(item.needs_review)
        self.assertFalse(order.sender_address.needs_review)

    def test_malformed_answer_is_treated_like_failure(self):
        for bad in ({}, {"po_number": "PO-1"}, {**GOOD_ANSWER, "lines": "none"}, None):
            order = extract_order(make_mail(), [], FakeModel(bad))
            self.assertEqual(order.lines, ())
            self.assertTrue(order.po_number.needs_review)

    def test_model_receives_body_sentences_and_attachment_chunks_with_ids(self):
        chunk = TextChunk(SourceRef("xlsx", "주문!B2"), "50")
        model = FakeModel(GOOD_ANSWER)
        extract_order(make_mail(), [chunk], model)
        self.assertEqual(
            model.seen_sources,
            [
                ("S1", "안녕하세요."),
                ("S2", "발주번호는 PO-1입니다."),
                ("S3", "양파 50kg 2박스, 단가 1,200원/kg 입니다."),
                ("S4", "50"),
            ],
        )

    def test_source_id_of_attachment_chunk_maps_to_cell_location(self):
        chunk = TextChunk(SourceRef("xlsx", "주문!B2"), "50")
        answer = {**GOOD_ANSWER, "ship_to": field("서울", "S4")}
        order = extract_order(make_mail(), [chunk], FakeModel(answer))
        self.assertEqual(order.ship_to.source, SourceRef("xlsx", "주문!B2"))

    def test_checked_variant_reports_whether_the_model_answered(self):
        ok = extract_order_checked(make_mail(), [], FakeModel(GOOD_ANSWER))
        self.assertTrue(ok.ok)
        self.assertEqual(ok.order.po_number.value, "PO-1")
        failed = extract_order_checked(make_mail(), [], FakeModel(error=ModelUnavailableError("x")))
        self.assertFalse(failed.ok)
        malformed = extract_order_checked(make_mail(), [], FakeModel({"po_number": "x"}))
        self.assertFalse(malformed.ok)
        empty = extract_order_checked(make_mail(body=""), [], FakeModel(GOOD_ANSWER))
        self.assertFalse(empty.ok)

    def test_empty_mail_does_not_call_model(self):
        model = FakeModel(GOOD_ANSWER)
        order = extract_order(make_mail(body=""), [], model)
        self.assertIsNone(model.seen_sources)
        self.assertTrue(order.po_number.needs_review)


if __name__ == "__main__":
    unittest.main()
