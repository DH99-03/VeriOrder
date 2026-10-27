from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime

from vibecoding_project.domain.order_repository import OrderRepository
from vibecoding_project.domain.orders import (
    Order,
    OrderHeader,
    OrderItem,
    OrderValidationError,
    register_order,
)
from vibecoding_project.domain.request import RequestStatus
from vibecoding_project.domain.request_flow import (
    TransitionError,
    change_status,
    record_processing_failure,
)
from vibecoding_project.domain.request_repository import RequestRepository
from vibecoding_project.domain.roles import Actor, Role

_SYSTEM = Actor("system", Role.SYSTEM)


@dataclass(frozen=True)
class RegistrationOutcome:
    ok: bool
    order: Order | None
    error: str = ""


def run_registration(
    requests: RequestRepository,
    orders: OrderRepository,
    request_id: str,
    *,
    customer_id: str,
    header: OrderHeader,
    items: Sequence[OrderItem],
    idempotency_key: str,
    at: datetime,
    new_order_id: Callable[[], str],
    new_order_number: Callable[[], str],
) -> RegistrationOutcome:
    """'처리 중'인 요청을 주문으로 등록하고 주문 번호와 함께 '완료'로 바꾼다(결과 없이 완료할 수 없다).

    - 같은 키로 다시 불러도 주문은 한 건이고, 이미 완료된 요청은 그대로 둔다.
    - 내용이 맞지 않으면 상태는 '처리 중'에 두고 실패 사유를 요청 기록에 남긴다(재시도 가능).
    - 주문은 만들었는데 완료 처리가 실패해도, 같은 키로 다시 부르면 기존 주문으로 완료한다.
    """
    request = requests.get(request_id)
    existing = orders.find_by_idempotency_key(idempotency_key)
    if request.status is RequestStatus.COMPLETED and existing is not None and existing.request_id == request_id:
        return RegistrationOutcome(True, existing)
    if request.status is not RequestStatus.PROCESSING:
        raise TransitionError(
            f"요청 {request_id}의 주문 등록을 거부했습니다. 원인: 현재 상태가 {request.status.label}입니다"
            "(등록은 '처리 중'인 요청만 합니다). 해결: 승인된 요청이 처리 중이 된 뒤에 등록해 주세요."
        )
    try:
        result = register_order(
            orders,
            request_id=request_id,
            customer_id=customer_id,
            header=header,
            items=items,
            idempotency_key=idempotency_key,
            at=at,
            new_order_id=new_order_id,
            new_order_number=new_order_number,
        )
    except OrderValidationError as error:
        failure = record_processing_failure(request, actor=_SYSTEM, at=at, reason=str(error))
        requests.save_transition(request, failure.request, failure.entry)
        return RegistrationOutcome(False, None, str(error))
    change_status(
        requests, request_id, RequestStatus.COMPLETED, actor=_SYSTEM, at=at, order_number=result.order.order_number
    )
    return RegistrationOutcome(True, result.order)
