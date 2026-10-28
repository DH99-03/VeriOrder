from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import Enum

from vibecoding_project.domain.market import Shown


class PriceCardError(ValueError):
    """단가 카드 계산에 쓸 수 없는 값(0 이하 단가, 음수 허용 오차 등)이다."""


class Verdict(str, Enum):
    """허용 오차 안이면 정상, 밖이면 경고. 허용 오차와 정확히 같으면 정상이다(spec Q-4, 경계 포함)."""

    NORMAL = "normal"
    WARNING = "warning"


# FR-038: 시세로는 알 수 없는 것. 단가 카드에 항상 함께 보인다
ALWAYS_UNKNOWN = ("등급·산지·규격 차이", "수량 할인·계약 조건")


@dataclass(frozen=True)
class Baseline:
    """기준가: 가장 최근 N개 기준일의 평균(시험 자료 P2: 최근 3일). 모자라면 있는 만큼만 쓰고 days_used로 드러낸다."""

    value: Decimal
    days_requested: int
    days_used: int
    last_date: date

    @property
    def enough(self) -> bool:
        return self.days_used >= self.days_requested


@dataclass(frozen=True)
class Assessment:
    deviation: Decimal  # (합의 단가 − 기준가) ÷ 기준가. 0.1이 +10%다
    low: Decimal  # 권장 범위 = 기준가 ± 허용 오차
    high: Decimal
    verdict: Verdict


@dataclass(frozen=True)
class TrendPoint:
    day: date
    baseline: Decimal
    deviation: Decimal


@dataclass(frozen=True)
class PriceCard:
    agreed: Decimal
    baseline: Baseline | None
    assessment: Assessment | None
    trend: tuple[TrendPoint, ...]
    shown: Shown | None  # 읽음·내용 없음·못 읽음과 받은 시각(화면이 그대로 보인다)
    unknown: tuple[str, ...] = field(default_factory=tuple)
    note: str = "시장 도매 기준가(참고)이며 단가를 자동으로 바꾸지 않습니다"  # D7, D8


def to_base_price(value: Decimal, factor_to_base: Decimal) -> Decimal:
    """시세 단위당 가격을 기본 단위당 가격으로 바꾼다. 예: 20개 21,200원, 20개 = 8kg → 2,650원/kg."""
    if factor_to_base <= 0:
        raise PriceCardError("단위 환산 값은 0보다 커야 합니다.")
    return value / factor_to_base


def baseline(prices: Sequence[tuple[date, Decimal]], days: int, *, until: date | None = None) -> Baseline | None:
    """prices는 (기준일, 기본 단위당 가격). until 이하의 가장 최근 days개 기준일을 평균한다. 값이 없으면 None이다."""
    if days < 1:
        raise PriceCardError("기준가 산정 일수는 1 이상이어야 합니다.")
    usable = sorted((p for p in prices if until is None or p[0] <= until), key=lambda p: p[0])[-days:]
    if not usable:
        return None
    return Baseline(sum(v for _, v in usable) / len(usable), days, len(usable), usable[-1][0])


def assess(agreed: Decimal, base: Baseline, tolerance_pct: Decimal) -> Assessment:
    if agreed <= 0:
        raise PriceCardError("합의 단가는 0보다 커야 합니다.")
    if tolerance_pct < 0:
        raise PriceCardError("허용 오차는 0 이상이어야 합니다.")
    spread = base.value * tolerance_pct / 100
    low, high = base.value - spread, base.value + spread
    verdict = Verdict.NORMAL if low <= agreed <= high else Verdict.WARNING
    return Assessment((agreed - base.value) / base.value, low, high, verdict)


def trend(agreed: Decimal, prices: Sequence[tuple[date, Decimal]], days: int, *, points: int = 30) -> tuple[TrendPoint, ...]:
    """편차 추이. 최근 points개 기준일마다 그날까지의 기준가로 합의 단가의 편차를 낸다(시세가 오르내린 흐름)."""
    if agreed <= 0:
        raise PriceCardError("합의 단가는 0보다 커야 합니다.")
    result = []
    for day in sorted({d for d, _ in prices})[-points:]:
        base = baseline(prices, days, until=day)
        if base:
            result.append(TrendPoint(day, base.value, (agreed - base.value) / base.value))
    return tuple(result)


def build_price_card(agreed: Decimal, prices: Sequence[tuple[date, Decimal]], *, days: int, tolerance_pct: Decimal | None,
                     shown: Shown | None = None, unit_mismatch: bool = False) -> PriceCard:
    """한 거래처·품목의 단가 카드. 시세가 없거나 단위가 맞지 않으면 비교하지 않고 이유를 "알 수 없는 것"에 적는다."""
    unknown = list(ALWAYS_UNKNOWN)
    if unit_mismatch:
        unknown.append("단위 불일치(환산 값이 없어 비교하지 않음)")
        return PriceCard(agreed, None, None, (), shown, tuple(unknown))
    base = baseline(prices, days)
    if base is None:
        unknown.append("시세 자료 없음")
        return PriceCard(agreed, None, None, (), shown, tuple(unknown))
    if not base.enough:
        unknown.append(f"시세 {base.days_used}일치뿐이라 기준가가 불안정함(요청 {base.days_requested}일)")
    if tolerance_pct is None:
        unknown.append("허용 오차 미설정(회사 설정)")
        return PriceCard(agreed, base, None, trend(agreed, prices, days), shown, tuple(unknown))
    return PriceCard(agreed, base, assess(agreed, base, tolerance_pct), trend(agreed, prices, days), shown, tuple(unknown))
