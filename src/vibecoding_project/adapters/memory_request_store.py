from dataclasses import replace
from datetime import datetime

from vibecoding_project.domain.request import AiStage, IntakeRequest
from vibecoding_project.domain.request_flow import ConcurrentChangeError, HistoryEntry
from vibecoding_project.domain.roles import Role


class MemoryRequestStore:
    """시험·시연용 메모리 저장소. 기록은 추가만 되고 고치거나 지우는 메서드가 없다."""

    def __init__(self) -> None:
        self._requests: dict[str, IntakeRequest] = {}
        self._history: dict[str, list[HistoryEntry]] = {}

    def create(self, request: IntakeRequest, *, at: datetime) -> None:
        self._requests[request.request_id] = request
        self._history[request.request_id] = [
            HistoryEntry(request.request_id, None, request.status, "system", Role.SYSTEM, at, "접수")
        ]

    def get(self, request_id: str) -> IntakeRequest:
        return self._requests[request_id]

    def history(self, request_id: str) -> tuple[HistoryEntry, ...]:
        return tuple(self._history[request_id])

    def update_ai_stage(self, request_id: str, stage: AiStage) -> None:
        self._requests[request_id] = replace(self._requests[request_id], ai_stage=stage)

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
