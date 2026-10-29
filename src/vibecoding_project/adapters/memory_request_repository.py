from dataclasses import replace
from datetime import datetime

from vibecoding_project.domain.matching import normalize_key
from vibecoding_project.domain.request import AiStage, IntakeRequest, RequestStatus
from vibecoding_project.domain.request_flow import ConcurrentChangeError, HistoryEntry
from vibecoding_project.domain.request_repository import (
    AttachmentOutcome,
    DuplicateMessageError,
    ExtractionRecord,
)
from vibecoding_project.domain.roles import Role


class MemoryRequestRepository:
    """시험·시연용 메모리 저장소. 실제 DB 어댑터(조각 22)는 같은 약속(RequestRepository)을 지킨다.

    요청 기록은 추가만 되고 고치거나 지우는 메서드가 없다."""

    def __init__(self) -> None:
        self._requests: dict[str, IntakeRequest] = {}
        self._by_message_id: dict[str, str] = {}
        self._history: dict[str, list[HistoryEntry]] = {}
        self._extractions: dict[str, list[ExtractionRecord]] = {}
        self._attachments: dict[str, tuple[AttachmentOutcome, ...]] = {}

    def find_by_message_id(self, message_id: str) -> IntakeRequest | None:
        request_id = self._by_message_id.get(message_id)
        return self._requests[request_id] if request_id else None

    def unprocessed(self, owner_id: str, limit: int) -> tuple[IntakeRequest, ...]:
        waiting = [r for r in self._requests.values() if r.owner_id == owner_id and r.ai_stage is AiStage.CLASSIFIED and r.status is RequestStatus.APPLIED and r.raw_eml]
        return tuple(sorted(waiting, key=lambda r: r.accepted_at)[:limit])

    def add(self, request: IntakeRequest, *, at: datetime) -> None:
        if request.message_id in self._by_message_id:
            raise DuplicateMessageError(request.message_id)
        self._requests[request.request_id] = request
        self._by_message_id[request.message_id] = request.request_id
        self._history[request.request_id] = [
            HistoryEntry(request.request_id, None, request.status, "system", Role.SYSTEM, at, "접수")
        ]

    def find_by_po_number(self, sender_address: str, po_number: str) -> tuple[IntakeRequest, ...]:
        sender, wanted = normalize_key(sender_address), normalize_key(po_number)
        found = []
        for request in self._requests.values():
            records = [r for r in self._extractions.get(request.request_id, []) if r.status == "ok"]
            value = records[-1].raw_json["po_number"]["value"] if records else None
            if normalize_key(request.sender_address) == sender and value and normalize_key(value) == wanted:
                found.append(request)
        return tuple(found)

    def get(self, request_id: str) -> IntakeRequest:
        return self._requests[request_id]

    def all(self) -> list[IntakeRequest]:
        return list(self._requests.values())

    def history(self, request_id: str) -> tuple[HistoryEntry, ...]:
        return tuple(self._history[request_id])

    def update_ai_stage(self, request_id: str, stage: AiStage) -> None:
        self._requests[request_id] = replace(self._requests[request_id], ai_stage=stage)

    def save_extraction(self, request_id: str, record: ExtractionRecord) -> None:
        self.get(request_id)  # 없으면 KeyError
        self._extractions.setdefault(request_id, []).append(record)

    def extractions(self, request_id: str) -> tuple[ExtractionRecord, ...]:
        return tuple(self._extractions.get(request_id, []))

    def save_attachments(self, request_id: str, outcomes: tuple[AttachmentOutcome, ...]) -> None:
        self.get(request_id)
        self._attachments[request_id] = outcomes

    def attachments(self, request_id: str) -> tuple[AttachmentOutcome, ...]:
        return self._attachments.get(request_id, ())

    def save_transition(
        self, before: IntakeRequest, after: IntakeRequest, entry: HistoryEntry
    ) -> None:
        """상태가 읽을 때와 같을 때만 저장한다(DB의 update ... where status = 이전 상태).

        AI 단계처럼 다른 칸이 그 사이 바뀐 것은 충돌로 보지 않고, 상태와 주문 번호만 덮어쓴다."""
        stored = self._requests[before.request_id]
        if stored.status != before.status:
            raise ConcurrentChangeError(
                f"요청 {before.request_id}가 읽은 뒤에 다른 사람에 의해 바뀌었습니다. 다시 열어 확인해 주세요."
            )
        self._requests[after.request_id] = replace(
            stored, status=after.status, order_number=after.order_number
        )
        self._history[after.request_id].append(entry)
