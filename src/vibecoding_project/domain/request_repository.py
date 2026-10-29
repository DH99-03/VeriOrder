from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from vibecoding_project.domain.request import AiStage, IntakeRequest
from vibecoding_project.domain.request_flow import HistoryEntry


class DuplicateMessageError(Exception):
    """같은 Message-ID가 이미 저장되어 있다(동시에 들어온 요청 포함)."""


@dataclass(frozen=True)
class ExtractionRecord:
    """추출 한 번의 원본 기록(ERD extractions). 다시 추출하면 줄이 늘어난다(이력 보존)."""

    created_at: datetime
    model_name: str
    status: str  # "ok" | "failed"
    raw_json: dict  # 확정된 추출 JSON 형식 그대로


@dataclass(frozen=True)
class AttachmentOutcome:
    """첨부를 읽었는지(ERD mail_attachments.readable). 못 읽어도 접수는 된다(EC-7)."""

    filename: str
    readable: bool
    error: str = ""
    content_type: str = ""
    size_bytes: int | None = None


class RequestRepository(Protocol):
    """요청(접수 건)과 요청 기록의 저장소. 실제 DB 어댑터는 이 약속을 지킨다.

    접수와 첫 요청 기록은 한 번에 저장하고(DB에서는 한 거래), 요청 기록은 추가만 한다.
    """

    def find_by_message_id(self, message_id: str) -> IntakeRequest | None: ...

    def unprocessed(self, owner_id: str, limit: int) -> tuple[IntakeRequest, ...]:
        """접수만 되고 AI가 아직 읽지 않은(분류됨) 신청 상태 요청. 오래된 것부터 최대 limit건.
        메일함 목록과 상관없이 DB만 보고 찾는다(라벨이 떼였거나 검색 기간을 넘긴 메일도 이어서 처리하려는 것)."""
        ...

    def add(self, request: IntakeRequest, *, at: datetime) -> None:
        """요청과 첫 요청 기록(from이 없음, 사유 '접수')을 함께 저장한다.
        같은 Message-ID가 이미 있으면 DuplicateMessageError."""
        ...

    def find_by_po_number(self, sender_address: str, po_number: str) -> tuple[IntakeRequest, ...]:
        """같은 발신 주소에서 온 요청 중, 가장 최근에 성공한 추출의 발주번호가 같은 것(공백·대소문자 무시)."""
        ...

    def get(self, request_id: str) -> IntakeRequest:
        """없으면 KeyError."""
        ...

    def history(self, request_id: str) -> tuple[HistoryEntry, ...]: ...

    def save_transition(
        self, before: IntakeRequest, after: IntakeRequest, entry: HistoryEntry
    ) -> None:
        """읽을 때와 상태가 달라졌으면 ConcurrentChangeError. 상태·주문 번호만 반영한다."""
        ...

    def update_ai_stage(self, request_id: str, stage: AiStage) -> None: ...

    def save_extraction(self, request_id: str, record: ExtractionRecord) -> None:
        """추가만 한다."""
        ...

    def extractions(self, request_id: str) -> tuple[ExtractionRecord, ...]: ...

    def save_attachments(self, request_id: str, outcomes: tuple[AttachmentOutcome, ...]) -> None:
        """가장 최근에 읽은 결과로 바꾼다(첨부는 메일에 딸린 것이라 이력을 쌓지 않는다)."""
        ...

    def attachments(self, request_id: str) -> tuple[AttachmentOutcome, ...]: ...
