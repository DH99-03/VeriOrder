from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class RequestStatus(str, Enum):
    """요청 상태는 이 다섯 가지뿐이다(CLAUDE.md 6-2). 값은 ERD의 코드(requests.status)이고 한국어는 label이다."""

    APPLIED = "requested"
    APPROVED = "approved"
    REJECTED = "rejected"
    PROCESSING = "processing"
    COMPLETED = "done"

    @property
    def label(self) -> str:
        return _STATUS_LABELS[self]


class AiStage(str, Enum):
    """AI 파이프라인 내부 단계(requests.ai_stage). 요청 상태와 별도 필드다."""

    CLASSIFIED = "classified"
    EXTRACTED = "extracted"
    NEEDS_REVIEW = "needs_review"
    WAITING_FOR_ANSWER = "awaiting_reply"

    @property
    def label(self) -> str:
        return _STAGE_LABELS[self]


_STATUS_LABELS = {
    RequestStatus.APPLIED: "신청",
    RequestStatus.APPROVED: "승인",
    RequestStatus.REJECTED: "반려",
    RequestStatus.PROCESSING: "처리 중",
    RequestStatus.COMPLETED: "완료",
}
_STAGE_LABELS = {
    AiStage.CLASSIFIED: "분류됨",
    AiStage.EXTRACTED: "추출됨",
    AiStage.NEEDS_REVIEW: "확인 필요",
    AiStage.WAITING_FOR_ANSWER: "보완 질문 대기",
}


@dataclass(frozen=True)
class IntakeRequest:
    """주문 메일 한 통이 접수되어 생긴 요청 카드.

    accepted_at은 우리가 접수한 시각(ERD created_at), mail_date는 메일 Date 헤더의 시각(ERD received_at)이다.
    """

    request_id: str
    message_id: str
    sender_address: str
    subject: str
    accepted_at: datetime
    status: RequestStatus
    ai_stage: AiStage
    raw_eml: bytes
    order_number: str | None = None
    mail_date: datetime | None = None
    in_reply_to: str | None = None  # 수정 메일 판정에 쓰는 회신 헤더(ERD mail_messages.in_reply_to)
    body_text: str = ""
    source: str = "upload"  # "upload"(.eml 업로드) | "gmail"
    owner_id: str | None = None  # 접수한 담당자(profiles.id). 개별 접수함이라 본인 건만 보고 처리한다. 접수할 때는 반드시 넣는다
