from vibecoding_project.domain.intake import DuplicateMessageError
from vibecoding_project.domain.request import IntakeRequest


class MemoryIntakeRepository:
    """시험·시연용 메모리 저장소. 실제 DB 어댑터는 ERD가 나온 뒤 같은 인터페이스로 만든다."""

    def __init__(self) -> None:
        self._by_message_id: dict[str, IntakeRequest] = {}

    def find_by_message_id(self, message_id: str) -> IntakeRequest | None:
        return self._by_message_id.get(message_id)

    def add(self, request: IntakeRequest) -> None:
        if request.message_id in self._by_message_id:
            raise DuplicateMessageError(request.message_id)
        self._by_message_id[request.message_id] = request

    def all(self) -> list[IntakeRequest]:
        return list(self._by_message_id.values())
