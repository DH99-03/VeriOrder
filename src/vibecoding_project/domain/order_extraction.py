from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from vibecoding_project.domain.extraction import (
    ExtractedField,
    ExtractedLine,
    ExtractedOrder,
    SourceRef,
)
from vibecoding_project.domain.mail import ParsedMail
from vibecoding_project.domain.sentences import split_sentences
from vibecoding_project.domain.source_text import TextChunk

_EMPTY = ExtractedField(None, None)


class ModelUnavailableError(RuntimeError):
    """모델이 답하지 못함(시간 초과, 거절, 네트워크 등). 값은 비워 '확인 필요'로 둔다."""


class OrderTextModel(Protocol):
    """글자 덩어리(id, 텍스트)를 읽어 주문 값을 돌려준다. 읽기만 하고 계산은 하지 않는다."""

    def extract(self, sources: list[tuple[str, str]]) -> dict: ...


@dataclass(frozen=True)
class ExtractionOutcome:
    order: ExtractedOrder
    ok: bool  # 모델이 쓸 수 있는 답을 줬는가(실패·빈 메일이면 False, 값은 비어 있음)


def extract_order(
    mail: ParsedMail, attachment_chunks: Sequence[TextChunk], model: OrderTextModel
) -> ExtractedOrder:
    return extract_order_checked(mail, attachment_chunks, model).order


def extract_order_checked(
    mail: ParsedMail, attachment_chunks: Sequence[TextChunk], model: OrderTextModel
) -> ExtractionOutcome:
    sender = ExtractedField(mail.sender_address, SourceRef("header", "From"))
    chunks = _body_chunks(mail) + list(attachment_chunks)
    if not chunks:
        return ExtractionOutcome(_empty_order(sender), ok=False)
    ids = {f"S{number}": chunk for number, chunk in enumerate(chunks, start=1)}
    try:
        answer = model.extract([(source_id, chunk.text) for source_id, chunk in ids.items()])
        return ExtractionOutcome(_to_order(sender, answer, ids), ok=True)
    except (ModelUnavailableError, KeyError, TypeError, AttributeError, ValueError):
        return ExtractionOutcome(_empty_order(sender), ok=False)


def _body_chunks(mail: ParsedMail) -> list[TextChunk]:
    return [
        TextChunk(SourceRef("body", f"{sentence.index}번째 문장"), sentence.text)
        for sentence in split_sentences(mail.body_text)
    ]


def _empty_order(sender: ExtractedField) -> ExtractedOrder:
    return ExtractedOrder(sender, _EMPTY, _EMPTY, _EMPTY, _EMPTY)


def _to_order(
    sender: ExtractedField, answer: dict, ids: dict[str, TextChunk]
) -> ExtractedOrder:
    if not isinstance(answer["lines"], list):
        raise TypeError("lines는 목록이어야 한다")
    return ExtractedOrder(
        sender_address=sender,
        po_number=_to_field(answer["po_number"], ids),
        ship_to=_to_field(answer["ship_to"], ids),
        desired_date=_to_field(answer["desired_date"], ids),
        currency=_to_field(answer["currency"], ids),
        lines=tuple(_to_line(raw, ids) for raw in answer["lines"]),
    )


def _to_line(raw: dict, ids: dict[str, TextChunk]) -> ExtractedLine:
    return ExtractedLine(
        product_name=_to_field(raw["product_name"], ids),
        quantity=_to_field(raw["quantity"], ids),
        unit=_to_field(raw["unit"], ids),
        unit_price=_to_field(raw["unit_price"], ids),
    )


def _to_field(raw: dict, ids: dict[str, TextChunk]) -> ExtractedField:
    value = str(raw["value"]).strip()
    if not value:
        return _EMPTY
    chunk = ids.get(str(raw["source"]))
    # 근거 위치를 대지 못하는 값은 믿지 않고 '확인 필요'로 둔다
    return ExtractedField(
        value, chunk.source if chunk else None, ambiguous=bool(raw["ambiguous"]) or chunk is None
    )
