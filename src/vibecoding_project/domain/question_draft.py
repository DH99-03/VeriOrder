"""필수 값이 빠진 주문 줄에 대해 거래처에 보낼 질문 메일 초안을 만든다(FR-018).

코드 템플릿이라 LLM을 쓰지 않고 같은 입력이면 같은 글이 나온다. 필수 값이 빠진 경우만 묻는다.
단가 누락, 허용 오차 밖, 상품 미매칭은 거래처에 묻지 않는다(담당자가 확인할 일).
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from vibecoding_project.domain.catalog import Product
from vibecoding_project.domain.normalize import NormalizedLine, NormalizedOrder
from vibecoding_project.domain.validation import IssueCode, LineCheck

# 이 순서대로 한 줄에 이어 쓴다
_ASKABLE = (
    IssueCode.QUANTITY_MISSING,
    IssueCode.QUANTITY_NOT_POSITIVE,
    IssueCode.UNIT_MISSING,
    IssueCode.UNIT_UNKNOWN,
    IssueCode.CURRENCY_MISSING,
)
_REPLY_PREFIX = re.compile(r"^\s*re\s*:", re.IGNORECASE)


@dataclass(frozen=True)
class QuestionItem:
    line_number: int
    label: str
    codes: tuple[IssueCode, ...]
    text: str


@dataclass(frozen=True)
class QuestionDraft:
    to_address: str
    subject: str
    body: str
    items: tuple[QuestionItem, ...]


def build_question_draft(
    *,
    sender_address: str,
    original_subject: str,
    customer_name: str | None,
    order: NormalizedOrder,
    checks: Sequence[LineCheck],
    products: Sequence[Product | None],
) -> QuestionDraft | None:
    items = tuple(
        item
        for number, (line, check, product) in enumerate(zip(order.lines, checks, products, strict=True), start=1)
        if (item := _item(number, line, check, product)) is not None
    )
    if not items:
        return None
    return QuestionDraft(sender_address, _subject(original_subject), _body(customer_name, items), items)


def _item(number: int, line: NormalizedLine, check: LineCheck, product: Product | None) -> QuestionItem | None:
    codes = tuple(code for code in _ASKABLE if code in {issue.code for issue in check.issues})
    if not codes:
        return None
    label = product.name if product else (line.product_name or f"{number}번째 줄")
    text = " ".join(_sentence(code, line, product) for code in codes)
    return QuestionItem(number, label, codes, text)


def _sentence(code: IssueCode, line: NormalizedLine, product: Product | None) -> str:
    if code is IssueCode.QUANTITY_MISSING:
        return "수량을 알려 주세요."
    if code is IssueCode.QUANTITY_NOT_POSITIVE:
        return "수량이 0 이하로 읽혀 다시 확인 부탁드립니다."
    if code is IssueCode.UNIT_MISSING:
        examples = ", ".join(product.units) if product else "kg, 박스"
        return f"단위를 알려 주세요. (예: {examples})"
    if code is IssueCode.UNIT_UNKNOWN:
        return f"'{line.unit}'은(는) 등록된 단위가 아닙니다. 단위를 다시 알려 주세요."
    return "단가의 통화(원, USD 등)를 알려 주세요."


def _subject(original: str) -> str:
    text = original.strip() or "주문 확인 문의"
    return text if _REPLY_PREFIX.match(text) else f"Re: {text}"


def _body(customer_name: str | None, items: Sequence[QuestionItem]) -> str:
    lines = [
        f"안녕하세요, {customer_name or '담당자'}님.",
        "보내 주신 주문 메일을 확인하던 중 아래 내용을 알 수 없어 문의드립니다.",
        "",
        *(f"{item.line_number}. {item.label}: {item.text}" for item in items),
        "",
        "확인해 주시면 바로 처리하겠습니다.",
        "감사합니다.",
    ]
    return "\n".join(lines)
