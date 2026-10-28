"""등록된 주문과 버전. 바뀐 값은 지우지 않고 이전 버전을 '대체됨'으로 남긴다(FR-014)."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from decimal import Decimal
from enum import Enum

from vibecoding_project.domain.order_repository import DuplicateOrderError, OrderRepository


class VersionState(str, Enum):
    """값은 ERD order_versions.state의 코드다."""

    CURRENT = "current"  # 유효
    SUPERSEDED = "superseded"  # 대체됨


class OrderValidationError(ValueError):
    """주문 내용을 받아들이지 못한 이유. 위치·원인·해결 힌트를 담는다."""


@dataclass(frozen=True)
class OrderItem:
    product_id: str
    quantity: Decimal
    unit: str
    base_quantity: Decimal  # 기본 단위로 환산한 수량(계산은 코드가 한다)
    unit_price: Decimal | None  # 원문 통화 단위의 단가. 원문에 없으면 None
    unit_price_krw: Decimal | None = None
    fx_rate: Decimal | None = None
    fx_as_of: date | None = None  # 환산에 쓴 환율의 기준일(EC-14)
    checks: dict[str, str] = field(default_factory=dict)  # 검증에서 걸린 것: 문제 코드 → 안내 문장(ERD order_items.checks)


@dataclass(frozen=True)
class OrderHeader:
    po_number: str | None
    ship_to: str | None
    desired_date: date | None
    currency: str | None


@dataclass(frozen=True)
class OrderVersion:
    version: int
    state: VersionState
    items: tuple[OrderItem, ...]
    header: OrderHeader
    from_request_id: str  # 이 버전을 만든 요청(수정 메일이면 다른 요청)
    created_at: datetime


@dataclass(frozen=True)
class Order:
    order_id: str
    order_number: str
    idempotency_key: str
    request_id: str
    customer_id: str
    versions: tuple[OrderVersion, ...]

    @property
    def current_version(self) -> OrderVersion:
        return next(v for v in self.versions if v.state is VersionState.CURRENT)


@dataclass(frozen=True)
class RegistrationResult:
    order: Order
    created: bool  # False면 같은 등록 요청이 이미 있어 기존 주문을 돌려준 것


def register_order(
    repo: OrderRepository,
    *,
    request_id: str,
    customer_id: str,
    header: OrderHeader,
    items: Sequence[OrderItem],
    idempotency_key: str,
    at: datetime,
    new_order_id: Callable[[], str],
    new_order_number: Callable[[], str],
) -> RegistrationResult:
    """같은 idempotency_key로 여러 번 불러도 주문은 한 건이다(FR-013). 번호는 새로 만들 때만 받는다."""
    existing = repo.find_by_idempotency_key(idempotency_key)
    if existing is not None:
        return RegistrationResult(existing, created=False)
    _check_content(customer_id, header, items)
    other = repo.find_by_request(request_id)
    if other is not None:
        if other.idempotency_key == idempotency_key:
            return RegistrationResult(other, created=False)
        raise OrderValidationError(
            f"요청 {request_id}의 주문 등록을 거부했습니다. 원인: 이 요청에는 이미 주문 {other.order_number}이(가) 있습니다"
            "(요청 한 건에 주문은 한 건). 해결: 수정이라면 기존 주문에 새 버전으로 더해 주세요. 확인 후 다시 시도해 주세요."
        )
    version = OrderVersion(1, VersionState.CURRENT, tuple(items), header, request_id, at)
    order = Order(new_order_id(), new_order_number(), idempotency_key, request_id, customer_id, (version,))
    try:
        repo.add(order)
    except DuplicateOrderError:
        winner = repo.find_by_idempotency_key(idempotency_key)  # 조회 직후 다른 요청이 먼저 저장한 경우
        if winner is None:
            raise
        return RegistrationResult(winner, created=False)
    return RegistrationResult(order, created=True)


def amend_order(
    repo: OrderRepository,
    order_id: str,
    *,
    items: Sequence[OrderItem],
    header: OrderHeader,
    from_request_id: str,
    at: datetime,
) -> Order:
    """새 버전을 더한다. 이전 유효 버전은 지우지 않고 '대체됨'으로 바꾼다. 바뀐 곳이 없으면 거부한다."""
    before = repo.get(order_id)
    _check_content(before.customer_id, header, items)
    current = before.current_version
    if current.items == tuple(items) and current.header == header:
        raise OrderValidationError(
            f"주문 {before.order_number}의 수정을 거부했습니다. 원인: 현재 버전과 바뀐 곳이 없습니다. "
            "해결: 바뀐 내용이 맞는지 확인해 주세요."
        )
    new_version = OrderVersion(current.version + 1, VersionState.CURRENT, tuple(items), header, from_request_id, at)
    kept = tuple(
        replace(v, state=VersionState.SUPERSEDED) if v.state is VersionState.CURRENT else v
        for v in before.versions
    )
    after = replace(before, versions=kept + (new_version,))
    repo.save_amendment(before, after)
    return after


def _check_content(customer_id: str, header: OrderHeader, items: Sequence[OrderItem]) -> None:
    if not customer_id.strip():
        raise _invalid("거래처", "거래처가 정해지지 않았습니다", "확인 화면에서 거래처를 골라 주세요")
    if not (header.currency or "").strip():
        raise _invalid("통화", "통화를 알 수 없습니다", "통화를 확인해 입력해 주세요")
    if not items:
        raise _invalid("항목", "주문 항목이 없습니다", "확인 화면의 항목을 확인해 주세요")
    for number, item in enumerate(items, start=1):
        if item.quantity <= 0 or item.base_quantity <= 0:
            raise _invalid(f"항목 {number}", "수량이 0 이하입니다", "수량과 단위를 확인해 주세요")
        if item.unit_price is not None and item.unit_price < 0:
            raise _invalid(f"항목 {number}", "단가가 음수입니다", "단가를 확인해 주세요")


def _invalid(where: str, cause: str, hint: str) -> OrderValidationError:
    return OrderValidationError(f"주문 내용({where})을 받아들이지 못했습니다. 원인: {cause}. 해결: {hint}.")
