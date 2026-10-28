import io
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from email.message import EmailMessage
from itertools import count
from pathlib import Path

from openpyxl import Workbook

from vibecoding_project.adapters.attachment_reader import read_attachment
from vibecoding_project.adapters.eml_parser import parse_eml
from vibecoding_project.adapters.memory_request_repository import MemoryRequestRepository
from vibecoding_project.domain.extraction_json import order_to_dict
from vibecoding_project.domain.intake import receive_mail
from vibecoding_project.domain.order_extraction import ModelUnavailableError
from vibecoding_project.domain.pipeline import process_mail
from vibecoding_project.domain.request import AiStage, RequestStatus

MAIL_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "mail"
NOW = datetime(2026, 5, 11, 9, 30, tzinfo=timezone.utc)
LATER = datetime(2026, 5, 11, 9, 35, tzinfo=timezone.utc)


def field(value: str, source: str = "", ambiguous: bool = False) -> dict:
    return {"value": value, "source": source, "ambiguous": ambiguous}


def line(name, qty, unit, price, source) -> dict:
    return {
        "product_name": field(name, source),
        "quantity": field(qty, source),
        "unit": field(unit, source) if unit else field(""),
        "unit_price": field(price, source) if price else field(""),
    }


# order_normal.eml의 문장: 3 발주번호, 4 납품지·납기, 5 양파, 6 대파
CLEAN_ANSWER = {
    "po_number": field("PO-2026-0511", "S3"),
    "ship_to": field("서울 본점", "S4"),
    "desired_date": field("2026-05-14", "S4"),
    "currency": field("원", "S5"),
    "lines": [
        line("양파", "50", "kg", "1,200원", "S5"),
        line("대파", "10", "kg", "2,500원", "S6"),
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


def read_mail(name: str) -> bytes:
    return (MAIL_DIR / name).read_bytes()


def eml_with_attachment(filename: str, data: bytes) -> bytes:
    message = EmailMessage()
    message["From"] = "buyer@sample-restaurant.example"
    message["Message-ID"] = f"<att-{filename}@sample-restaurant.example>"
    message["Subject"] = "첨부 주문"
    message.set_content("첨부 파일을 확인해 주세요.")
    message.add_attachment(data, maintype="application", subtype="octet-stream", filename=filename)
    return message.as_bytes()


def xlsx_bytes() -> bytes:
    book = Workbook()
    book.active["A1"] = "양파"
    book.active["B1"] = 50
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def accept(raw: bytes, repo):
    numbers = count(1)
    return receive_mail(raw, repo, now=NOW, new_id=lambda: f"req-{next(numbers)}", parse=parse_eml, owner_id="u-owner").request


def run(repo, request_id: str, model, at=LATER):
    return process_mail(
        request_id, repo, parse=parse_eml, read_attachment=read_attachment,
        model=model, model_name="fake-model", now=at,
    )


class ProcessMailTest(unittest.TestCase):
    def test_clean_extraction_moves_ai_stage_to_extracted(self):
        repo = MemoryRequestRepository()
        request = accept(read_mail("order_normal.eml"), repo)
        result = run(repo, request.request_id, FakeModel(CLEAN_ANSWER))
        self.assertEqual(result.request.ai_stage, AiStage.EXTRACTED)
        self.assertEqual(repo.get(request.request_id).ai_stage, AiStage.EXTRACTED)
        self.assertEqual(result.normalized.lines[0].quantity, Decimal("50"))
        self.assertFalse(result.normalized.needs_review)

    def test_extraction_is_saved_in_the_confirmed_json_shape(self):
        repo = MemoryRequestRepository()
        request = accept(read_mail("order_normal.eml"), repo)
        result = run(repo, request.request_id, FakeModel(CLEAN_ANSWER))
        record, = repo.extractions(request.request_id)
        self.assertEqual((record.status, record.model_name, record.created_at), ("ok", "fake-model", LATER))
        self.assertEqual(record.raw_json, order_to_dict(result.order))
        self.assertEqual(record.raw_json["po_number"]["source"], {"kind": "body", "location": "3번째 문장"})

    def test_unparseable_date_leaves_the_order_needing_review(self):
        repo = MemoryRequestRepository()
        request = accept(read_mail("order_normal.eml"), repo)
        answer = {**CLEAN_ANSWER, "desired_date": field("5월 14일", "S4")}
        result = run(repo, request.request_id, FakeModel(answer))
        self.assertEqual(result.request.ai_stage, AiStage.NEEDS_REVIEW)
        self.assertIn("desired_date", result.normalized.header_ambiguous_fields)

    def test_missing_unit_is_not_filled_and_needs_review(self):
        repo = MemoryRequestRepository()
        request = accept(read_mail("order_missing.eml"), repo)
        answer = {**CLEAN_ANSWER, "lines": [line("양파", "10", "", "", "S3")]}
        result = run(repo, request.request_id, FakeModel(answer))
        self.assertEqual(result.request.ai_stage, AiStage.NEEDS_REVIEW)
        self.assertIn("unit", result.normalized.lines[0].ambiguous_fields)
        self.assertIsNone(result.normalized.lines[0].unit)

    def test_model_failure_saves_failed_record_and_keeps_sender(self):
        repo = MemoryRequestRepository()
        request = accept(read_mail("order_normal.eml"), repo)
        result = run(repo, request.request_id, FakeModel(error=ModelUnavailableError("시간 초과")))
        record, = repo.extractions(request.request_id)
        self.assertEqual(record.status, "failed")
        self.assertEqual(result.request.ai_stage, AiStage.NEEDS_REVIEW)
        self.assertEqual(result.order.lines, ())
        self.assertEqual(result.order.sender_address.value, "purchase@sample-restaurant.example")

    def test_empty_mail_does_not_call_the_model(self):
        repo = MemoryRequestRepository()
        request = accept(read_mail("broken_empty_body.eml"), repo)
        model = FakeModel(CLEAN_ANSWER)
        result = run(repo, request.request_id, model)
        self.assertIsNone(model.seen_sources)
        self.assertEqual(repo.extractions(request.request_id)[0].status, "failed")
        self.assertEqual(result.request.ai_stage, AiStage.NEEDS_REVIEW)

    def test_unreadable_attachment_is_recorded_and_processing_continues(self):
        repo = MemoryRequestRepository()
        request = accept(eml_with_attachment("order.xlsx", b"not a zip"), repo)
        result = run(repo, request.request_id, FakeModel(CLEAN_ANSWER))
        outcome, = result.attachments
        self.assertEqual((outcome.filename, outcome.readable), ("order.xlsx", False))
        self.assertEqual((outcome.content_type, outcome.size_bytes), ("application/octet-stream", len(b"not a zip")))
        self.assertIn("읽지 못", outcome.error)
        self.assertEqual(repo.attachments(request.request_id), result.attachments)
        self.assertEqual(len(repo.extractions(request.request_id)), 1)
        self.assertEqual(result.request.ai_stage, AiStage.NEEDS_REVIEW)

    def test_readable_attachment_cells_reach_the_model(self):
        repo = MemoryRequestRepository()
        request = accept(eml_with_attachment("order.xlsx", xlsx_bytes()), repo)
        model = FakeModel(CLEAN_ANSWER)
        result = run(repo, request.request_id, model)
        self.assertTrue(result.attachments[0].readable)
        self.assertEqual(result.attachments[0].size_bytes, len(xlsx_bytes()))
        texts = [text for _, text in model.seen_sources]
        self.assertIn("양파", texts)
        self.assertIn("50", texts)

    def test_running_again_adds_a_record_and_keeps_the_old_one(self):
        repo = MemoryRequestRepository()
        request = accept(read_mail("order_normal.eml"), repo)
        run(repo, request.request_id, FakeModel(error=ModelUnavailableError("x")))
        run(repo, request.request_id, FakeModel(CLEAN_ANSWER))
        statuses = [record.status for record in repo.extractions(request.request_id)]
        self.assertEqual(statuses, ["failed", "ok"])
        self.assertEqual(repo.get(request.request_id).ai_stage, AiStage.EXTRACTED)

    def test_processing_never_changes_request_status_or_history(self):
        repo = MemoryRequestRepository()
        request = accept(read_mail("order_normal.eml"), repo)
        run(repo, request.request_id, FakeModel(CLEAN_ANSWER))
        self.assertEqual(repo.get(request.request_id).status, RequestStatus.APPLIED)
        self.assertEqual(len(repo.history(request.request_id)), 1)

    def test_unknown_request_raises(self):
        with self.assertRaises(KeyError):
            run(MemoryRequestRepository(), "nope", FakeModel(CLEAN_ANSWER))


if __name__ == "__main__":
    unittest.main()
