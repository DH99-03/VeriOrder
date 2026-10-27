from vibecoding_project.domain.order_repository import DuplicateOrderError
from vibecoding_project.domain.orders import Order
from vibecoding_project.domain.request_flow import ConcurrentChangeError


class MemoryOrderRepository:
    """시험·시연용 메모리 저장소. 실제 DB 어댑터(조각 22)는 같은 약속(OrderRepository)을 지킨다."""

    def __init__(self) -> None:
        self._orders: dict[str, Order] = {}

    def find_by_idempotency_key(self, key: str) -> Order | None:
        return next((o for o in self._orders.values() if o.idempotency_key == key), None)

    def find_by_request(self, request_id: str) -> Order | None:
        return next((o for o in self._orders.values() if o.request_id == request_id), None)

    def get(self, order_id: str) -> Order:
        return self._orders[order_id]

    def all(self) -> list[Order]:
        return list(self._orders.values())

    def add(self, order: Order) -> None:
        for other in self._orders.values():
            if (
                other.order_id == order.order_id
                or other.idempotency_key == order.idempotency_key
                or other.request_id == order.request_id
                or other.order_number == order.order_number
            ):
                raise DuplicateOrderError(order.order_number)
        self._orders[order.order_id] = order

    def save_amendment(self, before: Order, after: Order) -> None:
        stored = self._orders[before.order_id]
        if stored.current_version.version != before.current_version.version:
            raise ConcurrentChangeError(
                f"주문 {before.order_number}가 읽은 뒤에 다른 수정으로 바뀌었습니다. 다시 열어 확인해 주세요."
            )
        self._orders[after.order_id] = after
