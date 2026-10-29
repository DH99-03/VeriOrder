from dataclasses import dataclass, replace
import unicodedata
from datetime import datetime
from decimal import Decimal
from typing import Protocol

from vibecoding_project.domain.market import ReadStatus, StoredReading, describe
from vibecoding_project.domain.price_card import ALWAYS_UNKNOWN, PriceCard, build_price_card, to_base_price


class PriceCardLookupError(Exception):
    """사용자에게 그대로 보여 줘도 되는 한국어 문장만 담는다."""


class NoAgreedPrice(PriceCardLookupError):
    pass


class AgreedPriceUnusable(PriceCardLookupError):
    pass


@dataclass(frozen=True)
class AgreedPrice:
    """price_card_view의 한 줄: 거래처·품목의 가장 최근 등록 주문 단가. 수량·단위는 뷰에 열이 더해져야 채워진다."""

    customer_id: str
    customer_name: str
    product_id: str
    product_name: str
    base_unit: str
    order_no: str
    ordered_at: datetime
    unit_price_krw: Decimal | None
    quantity: Decimal | None
    base_quantity: Decimal | None


@dataclass(frozen=True)
class MarketLink:
    """상품과 시세 품목의 연결(product_market_map). factor_to_base는 시세 단위 1개가 기본 단위로 몇 개인지다."""

    source: str
    item_code: str
    market_unit: str
    factor_to_base: Decimal


@dataclass(frozen=True)
class CardSettings:
    tolerance_pct: Decimal | None
    baseline_days: int | None
    market_adapter: str | None


class PriceCardSource(Protocol):
    def latest_agreed(self, customer_id: str, product_id: str) -> AgreedPrice | None: ...
    def settings(self) -> CardSettings: ...
    def market_link(self, product_id: str, adapter: str | None) -> MarketLink | None: ...
    def history(self, source: str, item_code: str) -> list[StoredReading]: ...


@dataclass(frozen=True)
class PriceCardResult:
    agreed: AgreedPrice
    agreed_per_base: Decimal
    link: MarketLink | None
    tolerance_pct: Decimal | None
    card: PriceCard


def agreed_per_base_unit(agreed: AgreedPrice) -> Decimal:
    """주문 단위당 단가를 기본 단위당 단가로 바꾼다. 환산은 코드가 한다(FR-009). 계산할 수 없으면 이유를 말한다."""
    price, quantity, base_quantity = agreed.unit_price_krw, agreed.quantity, agreed.base_quantity
    if price is None or price <= 0:
        raise AgreedPriceUnusable("주문에 원화 단가가 없어 비교할 수 없습니다. 해결: 주문의 단가를 확인해 주세요.")
    if not quantity or not base_quantity or quantity <= 0 or base_quantity <= 0:
        raise AgreedPriceUnusable("주문 수량이나 단위 환산 값이 없어 기본 단위 단가를 만들 수 없습니다. 해결: 주문의 수량과 단위를 확인해 주세요.")
    return price * quantity / base_quantity


def lookup_price_card(source: PriceCardSource, customer_id: str, product_id: str) -> PriceCardResult:
    """거래처·품목 하나의 단가 카드를 만든다. 시세·허용 오차가 없거나 단위가 맞지 않으면 비교하지 않고 이유를 "알 수 없는 것"에 적는다."""
    agreed = source.latest_agreed(customer_id, product_id)
    if agreed is None:
        raise NoAgreedPrice("등록된 주문이 없어 단가 카드를 만들 수 없습니다. 해결: 거래처와 상품을 다시 고르거나 주문 등록 뒤에 확인해 주세요.")
    per_base = agreed_per_base_unit(agreed)
    settings = source.settings()
    link = source.market_link(product_id, settings.market_adapter)
    history = source.history(link.source, link.item_code) if link else []
    shown = describe(history)
    if settings.baseline_days is None:
        card = PriceCard(per_base, None, None, (), shown, (*ALWAYS_UNKNOWN, "기준가 산정 일수 미설정(회사 설정)"))
    else:
        card = build_price_card(per_base, _base_prices(link, history), days=settings.baseline_days,
                                tolerance_pct=settings.tolerance_pct, shown=shown, unit_mismatch=_mismatch(link, history))
    if link is None:
        card = replace(card, unknown=(*card.unknown, "이 상품에 연결된 시세 품목이 없음"))
    return PriceCardResult(agreed, per_base, link, settings.tolerance_pct, card)


def _read_values(history: list[StoredReading]) -> list[StoredReading]:
    return [h for h in history if h.reading.status is ReadStatus.READ and h.reading.value is not None]


def _unit_key(unit: str) -> str:
    # 수집(KAMIS)은 시세 단위를 "원/kg"로 저장하고 연결 표(product_market_map)는 사람이 "kg"로 적는다. 가격을 뜻하는 "원/"을 빼고,
    # 사람이 입력하는 쪽의 대소문자·공백·호환 문자(㎏)가 달라도 같은 단위로 본다.
    return unicodedata.normalize("NFKC", unit).strip().casefold().removeprefix("원/").strip()


def _mismatch(link: MarketLink | None, history: list[StoredReading]) -> bool:
    # 시세 줄의 단위가 연결에 적어 둔 시세 단위와 다르면 환산값이 맞지 않으므로 비교하지 않는다
    return link is not None and any(_unit_key(h.reading.unit) != _unit_key(link.market_unit) for h in _read_values(history))


def _base_prices(link: MarketLink | None, history: list[StoredReading]):
    if link is None:
        return []
    return [(h.reading.as_of, to_base_price(h.reading.value, link.factor_to_base)) for h in _read_values(history)]
