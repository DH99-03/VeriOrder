"""추출한 원문 문자열을 숫자·날짜·통화 코드로 바꾼다. 해석하지 못하면 None으로 두고 '확인 필요'에 올린다.

LLM이 아니라 코드가 하는 일이다(숫자 계산은 코드). 추측해서 채우지 않는다(EC-3).
지원하는 형식은 아래 몇 가지뿐이다. 연도가 없는 날짜("5월 14일") 등은 해석하지 않는다.
"""

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from vibecoding_project.domain.extraction import ExtractedLine, ExtractedOrder

_PRICE = re.compile(r"^([$₩€¥]?)\s*(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?\s*([^\d\s,.\-]*)$")
# 연도가 있는 날짜만 읽는다(연도는 추측하지 않는다). 뒤에 요일·시각·"까지/이전/전"이 붙어도 날짜만 읽고(H6),
# 요일이 적혀 있으면 날짜와 맞을 때만 읽는다. 화면의 isoDate(web/domain/registerBody.ts)와 같은 규칙이다
_DATE = re.compile(
    r"^(\d{4})\s*(?:[-./]|년)\s*(\d{1,2})\s*(?:[-./]|월)\s*(\d{1,2})\s*(?:일|\.)?"
    r"\s*(?:\(?\s*([월화수목금토일])(?:요일)?\s*\)?)?"
    r"\s*(?:(?:오전|오후|새벽|아침|낮|저녁|밤)\s*)?(?:(\d{1,2})\s*시(?:\s*\d{1,2}\s*분|\s*반)?|(\d{1,2}):\d{2})?"
    r"\s*(?:까지|이전|전)?\s*$"
)
_WEEKDAYS = "월화수목금토일"  # date.weekday() 순서(월=0)
_CURRENCIES = {
    "원": "KRW", "KRW": "KRW", "₩": "KRW",
    "USD": "USD", "$": "USD", "달러": "USD",
    "EUR": "EUR", "€": "EUR", "유로": "EUR",
}
_HEADER_FIELDS = ("po_number", "ship_to", "desired_date", "currency")
_LINE_FIELDS = ("product_name", "quantity", "unit", "unit_price")


def parse_decimal(text: str | None) -> Decimal | None:
    """'1,200', '50kg', '$12.50' 같은 문자열을 숫자로. 음수와 읽을 수 없는 값은 None."""
    parsed = _parse_price(text)
    return parsed[0] if parsed else None


def parse_unit_price(text: str | None) -> tuple[Decimal | None, str | None]:
    """단가 문자열을 (숫자, 통화 코드)로. 통화 표기가 없으면 코드는 None."""
    parsed = _parse_price(text)
    return parsed if parsed else (None, None)


def normalize_currency(text: str | None) -> str | None:
    if not text:
        return None
    return _CURRENCIES.get(text.strip().upper()) or _CURRENCIES.get(text.strip())


def parse_date(text: str | None) -> date | None:
    if not text:
        return None
    match = _DATE.match(text.strip())
    if not match:
        return None
    year, month, day, weekday, hour, clock_hour = match.groups()
    if any(h is not None and int(h) > 24 for h in (hour, clock_hour)):
        return None
    try:
        parsed = date(int(year), int(month), int(day))
    except ValueError:
        return None
    if weekday is not None and _WEEKDAYS[parsed.weekday()] != weekday:
        return None
    return parsed


def _parse_price(text: str | None) -> tuple[Decimal, str | None] | None:
    if not text:
        return None
    match = _PRICE.match(text.strip())
    if not match:
        return None
    prefix, whole, fraction, suffix = match.groups()
    value = Decimal(whole.replace(",", "") + (fraction or ""))
    # '1,200원/kg'처럼 단위가 붙어도 앞의 통화 표기만 본다. '50만원'의 만은 10,000을 곱한다
    mark = suffix.split("/")[0]
    if mark.startswith("만"):
        value, mark = value * 10000, mark[1:]
    currency = normalize_currency(prefix) or normalize_currency(mark)
    return value, currency


@dataclass(frozen=True)
class NormalizedLine:
    product_name: str | None
    quantity: Decimal | None
    unit: str | None
    unit_price: Decimal | None
    price_currency: str | None
    ambiguous_fields: tuple[str, ...]


@dataclass(frozen=True)
class NormalizedOrder:
    po_number: str | None
    ship_to: str | None
    desired_date: date | None
    currency: str | None
    lines: tuple[NormalizedLine, ...]
    header_ambiguous_fields: tuple[str, ...]

    @property
    def needs_review(self) -> bool:
        return bool(self.header_ambiguous_fields) or any(line.ambiguous_fields for line in self.lines)


def normalize_order(order: ExtractedOrder) -> NormalizedOrder:
    desired_date = parse_date(order.desired_date.value)
    currency = normalize_currency(order.currency.value)
    unreadable = {
        "desired_date": order.desired_date.value is not None and desired_date is None,
        "currency": order.currency.value is not None and currency is None,
    }
    return NormalizedOrder(
        po_number=order.po_number.value,
        ship_to=order.ship_to.value,
        desired_date=desired_date,
        currency=currency,
        lines=tuple(_normalize_line(line) for line in order.lines),
        header_ambiguous_fields=tuple(
            name
            for name in _HEADER_FIELDS
            if getattr(order, name).needs_review or unreadable.get(name, False)
        ),
    )


def _normalize_line(line: ExtractedLine) -> NormalizedLine:
    quantity = parse_decimal(line.quantity.value)
    unit_price, price_currency = parse_unit_price(line.unit_price.value)
    unreadable = {
        "quantity": line.quantity.value is not None and quantity is None,
        "unit_price": line.unit_price.value is not None and unit_price is None,
    }
    flagged = tuple(
        name
        for name in _LINE_FIELDS
        if getattr(line, name).needs_review or unreadable.get(name, False)
    )
    return NormalizedLine(
        product_name=line.product_name.value,
        quantity=quantity,
        unit=line.unit.value,
        unit_price=unit_price,
        price_currency=price_currency,
        ambiguous_fields=flagged,
    )
