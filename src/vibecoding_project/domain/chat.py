"""챗봇이 다루는 값 객체. 질문을 저장하지 않고(서버는 대화를 저장하지 않는다), 답의 숫자는 저장된 합의 값에서만 나온다(CLAUDE.md 6-3)."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import Enum


class ChatIntent(str, Enum):
    """질문 종류. 값은 /api/chat 응답의 intent다."""

    CURRENT_VALUE = "current_value"  # 질문 1: 현재 유효한 합의 값
    EVIDENCE = "evidence"  # 질문 2: 근거와 이전 값
    STATUS = "status"  # 질문 3: 협의 상태(Could, 데이터 출처 미정)
    ACTION_REQUEST = "action_request"  # 등록·발송·수정·합의 저장 시킴
    DRAFT_REQUEST = "draft_request"  # 질문 메일 초안 요청(Could)
    OUT_OF_SCOPE = "out_of_scope"
    UNCLEAR = "unclear"


class AgreementKind(str, Enum):
    """값은 ERD agreement_kind의 코드다."""

    UNIT_PRICE = "unit_price"
    QUANTITY = "quantity"
    DELIVERY_DATE = "delivery_date"
    OTHER = "other"

    @property
    def label(self) -> str:
        return _KIND_LABELS[self]


_KIND_LABELS = {
    AgreementKind.UNIT_PRICE: "단가",
    AgreementKind.QUANTITY: "수량",
    AgreementKind.DELIVERY_DATE: "납기",
    AgreementKind.OTHER: "기타 조건",
}


class ChatInputError(ValueError):
    """질문을 받아들이지 못한 이유. 위치·원인·해결 힌트를 담는다."""


@dataclass(frozen=True)
class ChatTurn:
    role: str  # "user" | "assistant"
    text: str


@dataclass(frozen=True)
class Classification:
    """질문 분류기가 돌려주는 것. 이름은 질문에 적힌 그대로의 글자이고, 회사 설정과 대조하는 일은 규칙 코드가 한다."""

    intent: ChatIntent
    customer_text: str | None = None
    product_text: str | None = None
    kind: AgreementKind | None = None


@dataclass(frozen=True)
class AgreementFact:
    """합의 사실 한 줄. 담당 일반 사용자가 근거 메일을 보고 확인한 값이다: 저장한 합의(ERD agreements) 또는 승인한 주문."""

    agreement_id: str
    customer_id: str
    product_id: str | None
    kind: AgreementKind
    value_number: Decimal | None
    value_date: date | None
    unit: str | None
    currency: str | None
    summary: str
    state: str  # "current" | "superseded"(대체됨)
    source_mail_id: str
    request_id: str | None
    effective_from: date | None = None
    recorded_at: datetime | None = None  # 기록된 시각. 합의와 승인한 주문 중 더 나중에 기록된 값이 현재 값이다
    origin: str = "agreement"  # "agreement"(저장한 합의) | "order"(승인한 주문)


@dataclass(frozen=True)
class Source:
    kind: str  # "mail" | "order"
    id: str
    request_id: str | None
    label: str


@dataclass(frozen=True)
class DraftTopic:
    """질문 메일 초안의 주제. request_text는 사용자가 쓴 요청 문장이며 모델에는 참고용 데이터로만 간다."""

    customer_name: str
    product_name: str | None
    kind: AgreementKind | None
    request_text: str


@dataclass(frozen=True)
class DraftText:
    subject: str
    body: str


@dataclass(frozen=True)
class DraftResult:
    """챗봇이 만든 초안. 저장하지 않은 글이다(담당자가 "저장"을 눌러야 보낼 메일함에 올라간다). problems는 검토에서 끝내 고치지 못한 점(비어 있으면 검토 통과)이다."""

    request_id: str
    subject: str
    body: str
    problems: tuple[str, ...]


@dataclass(frozen=True)
class ChatAnswer:
    text: str
    intent: ChatIntent
    refused: bool = False
    sources: tuple[Source, ...] = ()
    clarification: str | None = None
    draft: DraftResult | None = None
