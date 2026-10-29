"""단위 환산과 단가 검증. 계산은 모두 코드가 하고 LLM은 쓰지 않는다(FR-009). 같은 입력이면 같은 결과다."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import Enum

from vibecoding_project.domain.catalog import CompanySettings, Product
from vibecoding_project.domain.normalize import NormalizedLine, NormalizedOrder


class IssueCode(str, Enum):
    PRODUCT_UNMATCHED = "product_unmatched"
    QUANTITY_MISSING = "quantity_missing"
    QUANTITY_NOT_POSITIVE = "quantity_not_positive"
    QUANTITY_TOO_LARGE = "quantity_too_large"
    UNIT_MISSING = "unit_missing"
    UNIT_UNKNOWN = "unit_unknown"
    PRICE_MISSING = "price_missing"
    CURRENCY_MISSING = "currency_missing"
    FX_MISSING = "fx_missing"
    PRICE_OUT_OF_TOLERANCE = "price_out_of_tolerance"
    TOLERANCE_UNSET = "tolerance_unset"
    CONTRACT_PRICE_MISSING = "contract_price_missing"


@dataclass(frozen=True)
class Issue:
    code: IssueCode
    message: str  # 확인 화면에 그대로 보일 한국어 문장
    evidence: dict[str, str] = field(default_factory=dict)  # 판단에 쓴 값(근거)


@dataclass(frozen=True)
class FxRate:
    currency: str
    rate_to_krw: Decimal
    as_of: date


@dataclass(frozen=True)
class LineCheck:
    base_quantity: Decimal | None
    unit_price_per_base_krw: Decimal | None
    deviation_pct: Decimal | None
    fx_as_of: date | None
    issues: tuple[Issue, ...]

    @property
    def ok(self) -> bool:
        return not self.issues


def validate_lines(
    order: NormalizedOrder,
    products: Sequence[Product | None],
    settings: CompanySettings,
    fx: FxRate | None,
) -> tuple[LineCheck, ...]:
    if len(order.lines) != len(products):
        raise ValueError(f"줄 {len(order.lines)}개와 상품 {len(products)}개가 짝이 맞지 않습니다")
    return tuple(
        validate_line(line, product, settings, order.currency, fx)
        for line, product in zip(order.lines, products)
    )


def validate_line(
    line: NormalizedLine,
    product: Product | None,
    settings: CompanySettings,
    order_currency: str | None,
    fx: FxRate | None,
) -> LineCheck:
    issues: list[Issue] = []
    if product is None:
        issues.append(Issue(IssueCode.PRODUCT_UNMATCHED, "품명을 상품으로 매칭하지 못했습니다. 상품을 골라 주세요.", {}))
    factor = _unit_factor(line, product, issues)
    base_quantity = _base_quantity(line, factor, settings, issues)
    price, fx_as_of = _price_krw(line, product, order_currency, fx, issues)
    per_base = deviation = None
    if product is not None and price is not None and factor is not None:
        per_base = price / factor
        if product.contract_price is None:
            issues.append(Issue(IssueCode.CONTRACT_PRICE_MISSING, f"{product.name}에는 기준(계약) 단가가 없어 단가를 비교하지 못했습니다. 직접 확인해 주세요.", {}))
            return LineCheck(base_quantity, per_base, None, fx_as_of, tuple(issues))
        deviation = (per_base - product.contract_price) / product.contract_price * 100
        if settings.tolerance_pct is None:
            issues.append(Issue(IssueCode.TOLERANCE_UNSET, "회사 설정에 허용 오차가 없어 단가를 비교하지 못했습니다. 허용 오차를 입력해 주세요.", {}))
        else:
            _check_tolerance(price, factor, per_base, deviation, product, settings, issues)
    return LineCheck(base_quantity, per_base, deviation, fx_as_of, tuple(issues))


def _unit_factor(line: NormalizedLine, product: Product | None, issues: list[Issue]) -> Decimal | None:
    if line.unit is None:
        issues.append(Issue(IssueCode.UNIT_MISSING, "단위가 없습니다. 추측해서 채우지 않았으니 확인해 주세요.", {}))
        return None
    if product is None:
        return None
    if line.unit not in product.units:
        known = ", ".join(product.units)
        issues.append(
            Issue(IssueCode.UNIT_UNKNOWN, f"'{line.unit}'은(는) {product.name}의 등록된 단위가 아닙니다({known}).", {"known_units": known})
        )
        return None
    return product.units[line.unit]


def _base_quantity(
    line: NormalizedLine, factor: Decimal | None, settings: CompanySettings, issues: list[Issue]
) -> Decimal | None:
    if line.quantity is None:
        issues.append(Issue(IssueCode.QUANTITY_MISSING, "수량이 없거나 읽을 수 없습니다. 확인해 주세요.", {}))
        return None
    if line.quantity <= 0:
        issues.append(Issue(IssueCode.QUANTITY_NOT_POSITIVE, "수량이 0 이하입니다. 확인해 주세요.", {"quantity": str(line.quantity)}))
        return None
    if factor is None:
        return None
    base = line.quantity * factor
    limit = settings.max_base_quantity
    if limit is not None and base > limit:
        issues.append(
            Issue(IssueCode.QUANTITY_TOO_LARGE, f"기본 단위 수량 {base}이(가) 설정한 상한 {limit}을(를) 넘습니다.", {"base_quantity": str(base), "limit": str(limit)})
        )
    return base


def _price_krw(
    line: NormalizedLine,
    product: Product | None,
    order_currency: str | None,
    fx: FxRate | None,
    issues: list[Issue],
) -> tuple[Decimal | None, date | None]:
    """원화 단가와 쓴 환율의 기준일. 비교할 수 없으면 (None, None)이고 이유를 issues에 더한다."""
    if product is None:
        return None, None
    if line.unit_price is None:
        issues.append(Issue(IssueCode.PRICE_MISSING, "단가가 원문에 없습니다.", {}))
        return None, None
    currency = line.price_currency or order_currency
    if currency is None:
        issues.append(Issue(IssueCode.CURRENCY_MISSING, "단가의 통화를 알 수 없습니다. 확인해 주세요.", {}))
        return None, None
    if currency == "KRW":
        return line.unit_price, None
    if fx is None or fx.currency != currency:
        issues.append(
            Issue(IssueCode.FX_MISSING, f"{currency} 단가를 비교할 환율이 없어 비교하지 않았습니다.", {"currency": currency})
        )
        return None, None
    return line.unit_price * fx.rate_to_krw, fx.as_of


def _check_tolerance(
    price_krw: Decimal,
    factor: Decimal,
    per_base: Decimal,
    deviation: Decimal,
    product: Product,
    settings: CompanySettings,
    issues: list[Issue],
) -> None:
    # 나눗셈 오차가 경계 판정에 끼지 않도록 곱셈으로 비교한다(경계와 같으면 정상, Q-4)
    allowed = settings.tolerance_pct * product.contract_price * factor
    if abs(price_krw - product.contract_price * factor) * 100 <= allowed:
        return
    issues.append(
        Issue(
            IssueCode.PRICE_OUT_OF_TOLERANCE,
            f"단가가 계약 단가 {product.contract_price}원에서 허용 오차 {settings.tolerance_pct}%를 벗어났습니다(편차 {deviation:.2f}%).",
            {
                "unit_price_per_base_krw": str(per_base),
                "contract_price": str(product.contract_price),
                "tolerance_pct": str(settings.tolerance_pct),
                "deviation_pct": f"{deviation:.2f}",
            },
        )
    )
