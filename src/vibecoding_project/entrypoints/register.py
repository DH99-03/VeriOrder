from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from vibecoding_project.domain.order_items import ConfirmedLine, items_from_confirmed
from vibecoding_project.domain.orders import OrderHeader, OrderValidationError
from vibecoding_project.domain.request_flow import ConcurrentChangeError, TransitionError
from vibecoding_project.domain.roles import Role
from vibecoding_project.domain.workflow import WorkflowContext, process_approved
from vibecoding_project.entrypoints.auth import Caller, require_role
from vibecoding_project.entrypoints.http import HttpError, HttpRequest, HttpResponse, json_body
from vibecoding_project.entrypoints.serialize import order_to_screen_dict, request_to_dict


@dataclass(frozen=True)
class RegisterDependencies:
    authenticate: Callable[[str | None], Caller]
    context: Callable[[], WorkflowContext]
    now: Callable[[], datetime]
    new_order_id: Callable[[], str]
    new_order_number: Callable[[], str]


def register(request: HttpRequest, deps: RegisterDependencies) -> HttpResponse:
    """승인된 요청을, 담당자가 확인 화면에서 확정한 값으로 주문에 등록하고 완료로 만든다. 일반 역할만.

    환산 수량과 원화 단가는 서버가 계산한다. 등록 키는 요청마다 하나라 같은 요청을 다시 보내도 주문은 한 건이다."""
    if request.method != "POST":
        raise HttpError(405, "허용하지 않는 방식입니다. 해결: POST로 요청해 주세요.")
    caller = deps.authenticate(request.headers.get("authorization"))
    require_role(caller, (Role.GENERAL,), "주문을 등록")
    body = json_body(request)
    request_id, customer_id = body.get("request_id"), body.get("customer_id")
    if not isinstance(request_id, str) or not isinstance(customer_id, str):
        raise HttpError(400, "요청 값이 맞지 않습니다. 원인: request_id 또는 customer_id가 없습니다. 해결: 확인 화면에서 거래처를 골라 주세요.")
    header, lines = _header(body.get("header")), _lines(body.get("lines"))
    ctx = deps.context()
    try:
        _own(ctx.requests.get(request_id), caller)
        items = items_from_confirmed(lines, {p.id: p for p in ctx.catalog.products}, ctx.settings, header.currency, ctx.fx)
        outcome = process_approved(
            ctx.requests, ctx.orders, request_id, customer_id=customer_id, header=header, items=items,
            idempotency_key=f"request:{request_id}", at=deps.now(), new_order_id=deps.new_order_id,
            new_order_number=deps.new_order_number)
    except KeyError as error:
        raise HttpError(404, f"요청 {request_id}을(를) 찾을 수 없습니다. 원인: 없는 요청입니다. 해결: 목록을 새로 고쳐 주세요.") from error
    except (TransitionError, ConcurrentChangeError) as error:
        raise HttpError(409, str(error)) from error
    except OrderValidationError as error:
        raise HttpError(422, str(error)) from error
    if not outcome.ok:  # 상태는 '처리 중'에 두고 사유를 요청 기록에 남겼다. 고친 뒤 같은 요청으로 다시 등록할 수 있다
        raise HttpError(422, outcome.error)
    return HttpResponse(200, {"order": order_to_screen_dict(outcome.order), "request": request_to_dict(ctx.requests.get(request_id))})


def _own(found, caller: Caller) -> None:
    """서버 키로 읽으므로(DB의 RLS를 건너뜀) 소유자를 직접 확인한다. 남의 요청은 있는지도 알리지 않는다."""
    if found.owner_id != caller.user_id:
        raise KeyError(found.request_id)


def _header(raw) -> OrderHeader:
    if not isinstance(raw, dict):
        raise HttpError(400, "요청 값이 맞지 않습니다. 원인: header가 없습니다. 해결: 확인 화면의 헤더 값을 보내 주세요.")
    desired = raw.get("desired_date")
    try:
        desired_date = date.fromisoformat(desired) if desired else None
    except (TypeError, ValueError) as error:
        raise HttpError(400, "요청 값이 맞지 않습니다. 원인: desired_date가 YYYY-MM-DD 형식이 아닙니다. 해결: 납기 날짜를 확인해 주세요.") from error
    return OrderHeader(_text(raw.get("po_number")), _text(raw.get("ship_to")), desired_date, _text(raw.get("currency")))


def _lines(raw) -> list[ConfirmedLine]:
    if not isinstance(raw, list) or not all(isinstance(line, dict) for line in raw):
        raise HttpError(400, "요청 값이 맞지 않습니다. 원인: lines가 줄 목록이 아닙니다. 해결: 확인 화면의 줄 값을 보내 주세요.")
    return [ConfirmedLine(str(line.get("product_id", "")), _number(line.get("quantity"), "quantity", number), _text(line.get("unit")),
                          _number(line.get("unit_price"), "unit_price", number, optional=True), _text(line.get("price_currency")))
            for number, line in enumerate(raw, start=1)]


def _text(value) -> str | None:
    return value if isinstance(value, str) and value.strip() else None


def _number(value, name: str, line_number: int, optional: bool = False) -> Decimal | None:
    if value is None and optional:
        return None
    try:
        if not isinstance(value, str):
            raise InvalidOperation
        number = Decimal(value)
        if not number.is_finite():
            raise InvalidOperation
        return number
    except InvalidOperation as error:  # 숫자는 문자열로 받는다(소수 정밀도). float는 거부한다
        raise HttpError(400, f"요청 값이 맞지 않습니다. 원인: 줄 {line_number}의 {name}가 숫자 문자열이 아닙니다. 해결: 확인 화면의 값을 확인해 주세요.") from error
