from collections.abc import Callable
from datetime import date, datetime
from decimal import Decimal

from vibecoding_project.adapters.supabase_rest import SupabaseError
from vibecoding_project.adapters.supabase_rw import SupabaseRw
from vibecoding_project.domain.order_repository import DuplicateOrderError
from vibecoding_project.domain.orders import (
    Order, OrderHeader, OrderItem, OrderValidationError, OrderVersion, VersionState)
from vibecoding_project.domain.request_flow import ConcurrentChangeError

_SELECT = "*,order_versions(*,order_items(*))"


def next_order_number(rest: SupabaseRw) -> Callable[[], str]:
    """register_order의 new_order_number에 넘긴다. 번호는 DB 시퀀스가 예약한다(중간이 비어도 된다)."""
    return lambda: rest.rpc("next_order_no", {})


class SupabaseOrderRepository:
    """OrderRepository의 DB 구현. 저장은 DB 함수(add_order, amend_order, 서버 키 전용)가 한 번에 한다.

    규칙은 docs/features/orders-save.md를 따른다: 숫자는 문자열, 시각은 시간대 포함, 항목은 line_no 순서."""

    def __init__(self, rest: SupabaseRw) -> None:
        self._rest = rest

    def find_by_idempotency_key(self, key: str) -> Order | None:
        return self._find(idempotency_key=f"eq.{key}")

    def find_by_request(self, request_id: str) -> Order | None:
        return self._find(request_id=f"eq.{request_id}")

    def get(self, order_id: str) -> Order:
        found = self._find(id=f"eq.{order_id}")
        if found is None:
            raise KeyError(order_id)
        return found

    def add(self, order: Order) -> None:
        payload = {"order_id": order.order_id, "order_no": order.order_number, "idempotency_key": order.idempotency_key,
                   "request_id": order.request_id, "customer_id": order.customer_id,
                   "version": _version_json(order.current_version)}
        self._call("add_order", {"p_order": payload})

    def save_amendment(self, before: Order, after: Order) -> None:
        self._call("amend_order", {"p_order_id": after.order_id, "p_expected_version": before.current_version.version,
                                   "p_version": _version_json(after.current_version)})

    def _find(self, **filters: str) -> Order | None:
        rows = self._rest.select("orders", select=_SELECT, **filters)
        return _order(rows[0]) if rows else None

    def _call(self, name: str, args: dict) -> None:
        try:
            self._rest.rpc(name, args)
        except SupabaseError as error:
            raise _domain_error(error) from error


def _domain_error(error: SupabaseError) -> Exception:
    if error.reason == "duplicate_order":
        return DuplicateOrderError(error.message)
    if error.reason == "concurrent_change":
        return ConcurrentChangeError(error.message.split(":", 1)[-1].strip())
    if error.reason in ("invalid_input", "invalid_reference"):
        return OrderValidationError(f"주문 저장을 DB가 거부했습니다. 원인: {error.message}. 해결: 주문 내용과 참조(요청·거래처·상품)를 확인해 주세요.")
    if error.reason == "not_found":
        return KeyError(error.message)
    return error  # forbidden 등은 연결 설정 문제라 그대로 올려 보낸다


def _iso(moment: datetime) -> str:
    if moment.tzinfo is None:
        raise ValueError("시각에 시간대가 없습니다. DB 세션 시간대로 해석되어 밀리므로 시간대를 붙여 넘겨 주세요(예: tz=UTC).")
    return moment.isoformat()


def _text(value: Decimal | None) -> str | None:
    return None if value is None else str(value)


def _day(value: date | None) -> str | None:
    return None if value is None else value.isoformat()


def _version_json(version: OrderVersion) -> dict:
    header = version.header
    return {
        "version": version.version, "from_request_id": version.from_request_id, "created_at": _iso(version.created_at),
        "header": {"po_number": header.po_number, "ship_to": header.ship_to, "desired_date": _day(header.desired_date),
                   "currency": header.currency},
        "items": [{"product_id": i.product_id, "quantity": str(i.quantity), "unit": i.unit,
                   "base_quantity": str(i.base_quantity), "unit_price": _text(i.unit_price),
                   "unit_price_krw": _text(i.unit_price_krw), "fx_rate": _text(i.fx_rate), "fx_as_of": _day(i.fx_as_of),
                   "checks": i.checks} for i in version.items],
    }


def _order(row: dict) -> Order:
    versions = tuple(_version(v) for v in sorted(row["order_versions"], key=lambda v: v["version"]))
    return Order(row["id"], row["order_no"], row["idempotency_key"], row["request_id"], row["customer_id"], versions)


def _version(row: dict) -> OrderVersion:
    header = row["header"]
    desired = header.get("desired_date")
    items = tuple(_item(i) for i in sorted(row["order_items"], key=lambda i: i["line_no"]))
    return OrderVersion(row["version"], VersionState(row["state"]), items,
                        OrderHeader(header.get("po_number"), header.get("ship_to"),
                                    None if desired is None else date.fromisoformat(desired), header.get("currency")),
                        row["from_request_id"], datetime.fromisoformat(row["created_at"]))


def _item(row: dict) -> OrderItem:
    def number(key: str) -> Decimal | None:
        return None if row.get(key) is None else Decimal(str(row[key]))

    fx_as_of = row.get("fx_as_of")
    return OrderItem(row["product_id"], Decimal(str(row["quantity"])), row["unit"], Decimal(str(row["base_quantity"])),
                     number("unit_price"), number("unit_price_krw"), number("fx_rate"),
                     None if fx_as_of is None else date.fromisoformat(fx_as_of), dict(row.get("checks") or {}))
