from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from vibecoding_project.domain.extraction import ExtractedOrder
from vibecoding_project.domain.extraction_json import order_to_dict
from vibecoding_project.domain.mail import Attachment, ParsedMail
from vibecoding_project.domain.normalize import NormalizedOrder, normalize_order
from vibecoding_project.domain.order_extraction import OrderTextModel, extract_order_checked
from vibecoding_project.domain.request import AiStage, IntakeRequest
from vibecoding_project.domain.request_repository import (
    AttachmentOutcome,
    ExtractionRecord,
    RequestRepository,
)
from vibecoding_project.domain.source_text import AttachmentReadError, TextChunk


@dataclass(frozen=True)
class ProcessResult:
    request: IntakeRequest
    order: ExtractedOrder
    normalized: NormalizedOrder
    attachments: tuple[AttachmentOutcome, ...]


def process_mail(
    request_id: str,
    repo: RequestRepository,
    *,
    parse: Callable[[bytes], ParsedMail],
    read_attachment: Callable[[Attachment], list[TextChunk]],
    model: OrderTextModel,
    model_name: str,
    now: datetime,
) -> ProcessResult:
    """접수된 요청의 원본 메일을 읽어 첨부 읽기 → 추출 → 값 변환 → 저장 → AI 단계 갱신까지 한다.

    요청 상태와 요청 기록은 바꾸지 않는다(AI 단계만 바꾼다). 첨부를 못 읽어도, 모델이 실패해도
    멈추지 않고 그 사실을 남긴다(EC-7, FR-004). 다시 부르면 추출 기록이 한 줄 더 쌓인다.
    """
    request = repo.get(request_id)
    mail = parse(request.raw_eml)
    chunks, outcomes = _read_attachments(mail.attachments, read_attachment)
    extraction = extract_order_checked(mail, chunks, model)
    normalized = normalize_order(extraction.order)
    repo.save_attachments(request_id, outcomes)
    repo.save_extraction(
        request_id,
        ExtractionRecord(now, model_name, "ok" if extraction.ok else "failed", order_to_dict(extraction.order)),
    )
    unreadable = any(not outcome.readable for outcome in outcomes)
    needs_review = not extraction.ok or normalized.needs_review or unreadable
    repo.update_ai_stage(request_id, AiStage.NEEDS_REVIEW if needs_review else AiStage.EXTRACTED)
    return ProcessResult(repo.get(request_id), extraction.order, normalized, outcomes)


def _read_attachments(
    attachments: tuple[Attachment, ...],
    read_attachment: Callable[[Attachment], list[TextChunk]],
) -> tuple[list[TextChunk], tuple[AttachmentOutcome, ...]]:
    chunks: list[TextChunk] = []
    outcomes: list[AttachmentOutcome] = []
    for attachment in attachments:
        try:
            chunks.extend(read_attachment(attachment))
            outcomes.append(AttachmentOutcome(attachment.filename, True, "", attachment.content_type, len(attachment.data)))
        except AttachmentReadError as error:
            outcomes.append(
                AttachmentOutcome(attachment.filename, False, str(error), attachment.content_type, len(attachment.data))
            )
    return chunks, tuple(outcomes)
