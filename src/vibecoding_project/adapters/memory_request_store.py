from datetime import datetime

from vibecoding_project.domain.request import IntakeRequest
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

    def save_transition(
        self, before: IntakeRequest, after: IntakeRequest, entry: HistoryEntry
    ) -> None:
        if self._requests[before.request_id] != before:
            raise ConcurrentChangeError(
                f"요청 {before.request_id}가 읽은 뒤에 다른 사람에 의해 바뀌었습니다. 다시 열어 확인해 주세요."
            )
        self._requests[after.request_id] = after
        self._history[after.request_id].append(entry)
