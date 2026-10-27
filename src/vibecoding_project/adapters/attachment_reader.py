import io
from pathlib import PurePath

from openpyxl import load_workbook
from pypdf import PdfReader

from vibecoding_project.domain.extraction import SourceRef
from vibecoding_project.domain.mail import Attachment
from vibecoding_project.domain.source_text import TextChunk


class AttachmentReadError(ValueError):
    """위치(파일 이름)·원인·해결 힌트를 함께 담은 첨부 읽기 오류."""


def read_attachment(attachment: Attachment) -> list[TextChunk]:
    suffix = PurePath(attachment.filename).suffix.lower()
    if suffix == ".xlsx":
        return _read_xlsx(attachment)
    if suffix == ".pdf":
        return _read_pdf(attachment)
    raise AttachmentReadError(
        f"첨부 '{attachment.filename}'을(를) 읽지 못했습니다. "
        "원인: 지원하지 않는 형식입니다(엑셀 .xlsx, 텍스트형 PDF만 읽습니다). "
        "해결: 지원하는 형식으로 다시 받거나 담당자가 값을 직접 입력해 주세요."
    )


def _read_xlsx(attachment: Attachment) -> list[TextChunk]:
    try:
        book = load_workbook(io.BytesIO(attachment.data), read_only=True, data_only=True)
        chunks = [
            TextChunk(SourceRef("xlsx", f"{sheet.title}!{cell.coordinate}"), str(cell.value).strip())
            for sheet in book.worksheets
            for row in sheet.iter_rows()
            for cell in row
            if cell.value is not None and str(cell.value).strip()
        ]
        book.close()
        return chunks
    except Exception as error:  # 외부 파일 경계: 어떤 손상이든 같은 오류로 알린다
        raise _unreadable(attachment, "엑셀 파일이 손상되었거나 .xlsx 형식이 아닙니다") from error


def _read_pdf(attachment: Attachment) -> list[TextChunk]:
    try:
        reader = PdfReader(io.BytesIO(attachment.data))
        texts = [(page.extract_text() or "").strip() for page in reader.pages]
    except Exception as error:  # 외부 파일 경계
        raise _unreadable(attachment, "PDF 파일이 손상되었거나 PDF 형식이 아닙니다") from error
    return [
        TextChunk(SourceRef("pdf", f"{number}쪽"), text)
        for number, text in enumerate(texts, start=1)
        if text
    ]


def _unreadable(attachment: Attachment, cause: str) -> AttachmentReadError:
    return AttachmentReadError(
        f"첨부 '{attachment.filename}'을(를) 읽지 못했습니다. 원인: {cause}. "
        "해결: 원본 파일이 열리는지 확인하고 다시 올려 주세요."
    )
