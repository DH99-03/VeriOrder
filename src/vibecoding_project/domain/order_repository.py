from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from vibecoding_project.domain.orders import Order


class DuplicateOrderError(Exception):
    """같은 등록 키, 같은 요청, 같은 주문 번호의 주문이 이미 있다(동시에 들어온 요청 포함)."""


class OrderRepository(Protocol):
    """주문 저장소. 실제 DB 어댑터(조각 22)는 이 약속을 지킨다. 대체된 버전은 지우지 않는다."""

    def find_by_idempotency_key(self, key: str) -> "Order | None": ...

    def find_by_request(self, request_id: str) -> "Order | None": ...

    def get(self, order_id: str) -> "Order":
        """없으면 KeyError."""
        ...

    def add(self, order: "Order") -> None:
        """등록 키·요청·주문 번호 중 하나라도 이미 있으면 DuplicateOrderError."""
        ...

    def save_amendment(self, before: "Order", after: "Order") -> None:
        """읽을 때와 현재 버전 번호가 달라졌으면 ConcurrentChangeError."""
        ...
