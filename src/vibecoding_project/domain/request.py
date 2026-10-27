from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class RequestStatus(str, Enum):
    """요청 상태는 이 다섯 가지뿐이다(CLAUDE.md 6-2). AI 단계와 섞지 않는다."""

    APPLIED = "신청"
    APPROVED = "승인"
    REJECTED = "반려"
    PROCESSING = "처리 중"
    COMPLETED = "완료"


class AiStage(str, Enum):
    """AI 파이프라인 내부 단계. 요청 상태와 별도 필드다."""

    CLASSIFIED = "분류됨"
    EXTRACTED = "추출됨"
    NEEDS_REVIEW = "확인 필요"
    WAITING_FOR_ANSWER = "보완 질문 대기"


@dataclass(frozen=True)
class IntakeRequest:
    """주문 메일 한 통이 접수되어 생긴 요청 카드."""

    request_id: str
    message_id: str
    sender_address: str
    subject: str
    received_at: datetime
    status: RequestStatus
    ai_stage: AiStage
    raw_eml: bytes
    order_number: str | None = None
