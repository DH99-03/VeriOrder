from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal

from vibecoding_project.adapters.supabase_rest import SupabaseRest
from vibecoding_project.domain.chat import AgreementFact, AgreementKind

_SELECT = ("id,desired_date,currency,order_versions(state,created_at,from_request_id,requests(mail_message_id),"
           "order_items(product_id,quantity,unit,unit_price))")


class SupabaseOrderReader:
    """AgreementReader의 DB 구현: 승인해서 등록한 주문의 단가·수량·납기를 읽는다. **로그인한 사용자의 토큰으로 만든 클라이언트를 받는다.**

    주문의 행 단위 권한(owns_order)이 본인이 접수한 주문만 보이게 막는다. 읽기만 한다.
    같은 거래처·품목의 주문이 여러 개이거나 버전이 바뀌었으면 가장 나중에 기록된 현재 버전이 현재 값이고 나머지는 이전 값이다."""

    def __init__(self, rest: SupabaseRest) -> None:
        self._rest = rest

    def current(self, customer_id: str, product_id: str | None, kind: AgreementKind) -> AgreementFact | None:
        return self._split(customer_id, product_id, kind)[0]

    def superseded(self, customer_id: str, product_id: str | None, kind: AgreementKind) -> tuple[AgreementFact, ...]:
        return self._split(customer_id, product_id, kind)[1]

    def _split(self, customer_id: str, product_id: str | None, kind: AgreementKind) -> tuple[AgreementFact | None, tuple[AgreementFact, ...]]:
        if product_id is None or kind is AgreementKind.OTHER:  # 주문은 품목 단위이고 "그 밖의 조건"은 주문에 없다
            return None, ()
        orders = self._rest.select("orders", select=_SELECT, customer_id=f"eq.{customer_id}")
        facts = sorted((f for o in orders for f in _facts(o, product_id, kind)), key=lambda f: f.recorded_at, reverse=True)
        chosen = next((f for f in facts if f.state == "current"), None)
        return chosen, tuple(replace(f, state="superseded") for f in facts if f is not chosen)


def _facts(order: dict, product_id: str, kind: AgreementKind) -> list[AgreementFact]:
    facts = []
    for version in order.get("order_versions") or []:
        mail_id = (version.get("requests") or {}).get("mail_message_id")
        item = next((i for i in version.get("order_items") or [] if i.get("product_id") == product_id), None)
        if mail_id is None or item is None:
            continue
        number, day, unit = None, None, item.get("unit")
        if kind is AgreementKind.UNIT_PRICE:
            number = item.get("unit_price")
        elif kind is AgreementKind.QUANTITY:
            number = item.get("quantity")
        else:
            day = order.get("desired_date")
            unit = None
        if number is None and day is None:
            continue
        facts.append(AgreementFact(
            agreement_id=order["id"], customer_id="", product_id=product_id, kind=kind,
            value_number=None if number is None else Decimal(str(number)), value_date=None if day is None else date.fromisoformat(day),
            unit=unit, currency=order.get("currency") if kind is AgreementKind.UNIT_PRICE else None,
            summary="승인한 주문", state=version["state"], source_mail_id=mail_id, request_id=version.get("from_request_id"),
            recorded_at=datetime.fromisoformat(version["created_at"]), origin="order"))
    return facts
