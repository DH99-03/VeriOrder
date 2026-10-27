import io
import sys
import unittest
from pathlib import Path

from openpyxl import Workbook

sys.path.insert(0, str(Path(__file__).resolve().parent))

from pdf_builder import build_pdf  # noqa: E402
from vibecoding_project.adapters.attachment_reader import (  # noqa: E402
    AttachmentReadError,
    read_attachment,
)
from vibecoding_project.domain.extraction import SourceRef  # noqa: E402
from vibecoding_project.domain.mail import Attachment  # noqa: E402


def xlsx_bytes() -> bytes:
    book = Workbook()
    sheet = book.active
    sheet.title = "주문"
    sheet["A1"] = "품명"
    sheet["B1"] = "수량"
    sheet["A2"] = "양파"
    sheet["B2"] = 50
    sheet["C3"] = "  "  # 공백뿐인 칸은 건너뛴다
    other = book.create_sheet("메모")
    other["A1"] = "급함"
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


class ReadXlsxTest(unittest.TestCase):
    def test_each_nonblank_cell_has_sheet_and_cell_location(self):
        chunks = read_attachment(Attachment("order.xlsx", "application/octet-stream", xlsx_bytes()))
        by_source = {chunk.source: chunk.text for chunk in chunks}
        self.assertEqual(by_source[SourceRef("xlsx", "주문!A1")], "품명")
        self.assertEqual(by_source[SourceRef("xlsx", "주문!B2")], "50")
        self.assertEqual(by_source[SourceRef("xlsx", "메모!A1")], "급함")
        self.assertEqual(len(chunks), 5)

    def test_corrupted_xlsx_raises_error_with_hint(self):
        with self.assertRaises(AttachmentReadError) as raised:
            read_attachment(Attachment("order.xlsx", "application/octet-stream", b"not a zip"))
        self.assertIn("order.xlsx", str(raised.exception))
        self.assertIn("확인", str(raised.exception))


class ReadPdfTest(unittest.TestCase):
    def test_each_page_text_has_page_location(self):
        data = build_pdf(["Onion 50kg", "Leek 10kg"])
        chunks = read_attachment(Attachment("order.pdf", "application/pdf", data))
        self.assertEqual(
            [(chunk.source, chunk.text) for chunk in chunks],
            [
                (SourceRef("pdf", "1쪽"), "Onion 50kg"),
                (SourceRef("pdf", "2쪽"), "Leek 10kg"),
            ],
        )

    def test_pdf_without_text_returns_no_chunks(self):
        data = build_pdf([""])
        self.assertEqual(read_attachment(Attachment("scan.pdf", "application/pdf", data)), [])

    def test_corrupted_pdf_raises_error_with_hint(self):
        with self.assertRaises(AttachmentReadError) as raised:
            read_attachment(Attachment("broken.pdf", "application/pdf", b"%PDF-1.4 garbage"))
        self.assertIn("broken.pdf", str(raised.exception))


class UnsupportedAttachmentTest(unittest.TestCase):
    def test_unknown_extension_raises_error(self):
        with self.assertRaises(AttachmentReadError) as raised:
            read_attachment(Attachment("photo.png", "image/png", b"\x89PNG"))
        self.assertIn("photo.png", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
