"""담당자가 확인 화면에서 확정한 줄에서 주문 항목을 만든다. 환산과 원화 단가는 여기서 코드가 계산하고 화면이 보낸 값을 믿지 않는다."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal

from vibecoding_project.domain.catalog import CompanySettings, Product
from vibecoding_project.domain.normalize import NormalizedLine
from vibecoding_project.domain.orders import OrderItem, OrderValidationError
from vibecoding_project.domain.validation import FxRate, validate_line


@dataclass(frozen=True)
class ConfirmedLine:
    """화면이 보내는 확정 값. 수량 환산값(base_quantity)과 원화 단가는 받지 않는다."""

    product_id: str
    quantity: Decimal
    unit: str | None
    unit_price: Decimal | None
    price_currency: str | None


def items_from_confirmed(
    lines: Sequence[ConfirmedLine],
    products: Mapping[str, Product],
    settings: CompanySettings,
    order_currency: str | None,
    fx: FxRate | None,
) -> tuple[OrderItem, ...]:
    """검증에서 걸린 문제는 항목의 checks에 기록으로 남기고(담당자가 보고 확정한 것), 환산할 수 없으면 거부한다."""
    if not lines:
        raise _invalid("항목", "주문 항목이 없습니다", "확인 화면의 항목을 확인해 주세요")
    return tuple(_item(number, line, products, settings, order_currency, fx) for number, line in enumerate(lines, start=1))


def _item(
    number: int,
    line: ConfirmedLine,
    products: Mapping[str, Product],
    settings: CompanySettings,
    order_currency: str | None,
    fx: FxRate | None,
) -> OrderItem:
    where = f"항목 {number}"
    product = products.get(line.product_id)
    if product is None:
        raise _invalid(where, f"상품 {line.product_id}을(를) 회사 설정에서 찾을 수 없습니다", "상품을 다시 골라 주세요")
    normalized = NormalizedLine(product.name, line.quantity, line.unit, line.unit_price, line.price_currency, ())
    check = validate_line(normalized, product, settings, order_currency, fx)
    if check.base_quantity is None:
        messages = " ".join(issue.message for issue in check.issues)
        raise _invalid(where, f"수량을 기본 단위로 바꿀 수 없습니다. {messages}", "수량과 단위를 확인해 주세요")
    per_base = check.unit_price_per_base_krw
    price_krw = None if per_base is None else per_base * product.units[line.unit]
    return OrderItem(
        product_id=product.id, quantity=line.quantity, unit=line.unit, base_quantity=check.base_quantity,
        unit_price=line.unit_price, unit_price_krw=price_krw, fx_rate=fx.rate_to_krw if check.fx_as_of and fx else None,
        fx_as_of=check.fx_as_of, checks={issue.code.value: issue.message for issue in check.issues},
    )


def _invalid(where: str, cause: str, hint: str) -> OrderValidationError:
    return OrderValidationError(f"주문 내용({where})을 받아들이지 못했습니다. 원인: {cause}. 해결: {hint}.")
