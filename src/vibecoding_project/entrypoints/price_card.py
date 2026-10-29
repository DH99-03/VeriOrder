import json
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from vibecoding_project.domain.market import ReadStatus
from vibecoding_project.domain.price_card import Verdict
from vibecoding_project.domain.price_card_lookup import (
    AgreedPriceUnusable,
    NoAgreedPrice,
    PriceCardResult,
    PriceCardSource,
    lookup_price_card,
)
from vibecoding_project.domain.roles import Role
from vibecoding_project.entrypoints.auth import Caller, require_role
from vibecoding_project.entrypoints.http import HttpError, HttpRequest, HttpResponse

# IA: 관리자는 S-08만, 경영은 S-09만 본다. 분석은 일반(영업지원팀)과 경영만 조회한다(읽기 전용)
VIEWERS = (Role.GENERAL, Role.MANAGEMENT)
BASIS = "시장 도매 기준가(참고)"  # 판매가가 아니고 마진·이익은 계산하지 않는다(CLAUDE.md 6-3)
_STATUS_LABEL = {ReadStatus.READ: "읽음", ReadStatus.EMPTY: "내용 없음", ReadStatus.FAILED: "못 읽음"}
_VERDICT_LABEL = {Verdict.NORMAL: "정상", Verdict.WARNING: "경고"}  # 색만으로 구분하지 않게 글자도 준다


@dataclass(frozen=True)
class PriceCardDependencies:
    authenticate: Callable[[str | None], Caller]
    source_for: Callable[[Caller], PriceCardSource]


def price_card(request: HttpRequest, query: Mapping[str, str], deps: PriceCardDependencies) -> HttpResponse:
    """거래처·품목 하나의 단가 카드를 돌려준다(읽기 전용). 일반과 경영만, 관리자는 403."""
    if request.method != "GET":
        raise HttpError(405, "허용하지 않는 방식입니다. 해결: GET으로 거래처와 상품을 넣어 요청해 주세요.")
    started = time.perf_counter()
    caller = deps.authenticate(request.headers.get("authorization"))
    authed = time.perf_counter()
    require_role(caller, VIEWERS, "단가 분석을 조회")
    customer_id, product_id = _uuid(query, "customer_id", "거래처"), _uuid(query, "product_id", "상품")
    try:
        result = lookup_price_card(deps.source_for(caller), customer_id, product_id)
    except NoAgreedPrice as error:
        raise HttpError(404, str(error)) from error
    except AgreedPriceUnusable as error:
        raise HttpError(422, str(error)) from error
    finally:
        _log_timing(started, authed)
    return HttpResponse(200, card_to_dict(result))


def _log_timing(started: float, authed: float) -> None:
    # 분석 화면이 느린 원인을 운영 로그로 나눠 보려는 임시 기록이다. 인증과 카드 계산의 시간만 남긴다
    done = time.perf_counter()
    print(json.dumps({"perf": "price_card", "auth_ms": round((authed - started) * 1000), "lookup_ms": round((done - authed) * 1000)}), flush=True)


def _uuid(query: Mapping[str, str], name: str, label: str) -> str:
    value = query.get(name, "")
    try:
        return str(UUID(value))
    except ValueError:
        raise HttpError(400, f"{label}를 읽지 못했습니다. 원인: {name} 값이 없거나 올바르지 않습니다. 해결: 목록에서 {label}를 다시 골라 주세요.") from None


def _money(value: Decimal | None) -> str | None:
    return None if value is None else str(value.quantize(Decimal("0.01")))


def _pct(ratio: Decimal) -> str:
    return str((ratio * 100).quantize(Decimal("0.1")))


def card_to_dict(result: PriceCardResult) -> dict:
    agreed, card, link = result.agreed, result.card, result.link
    return {
        "customer": {"id": agreed.customer_id, "name": agreed.customer_name},
        "product": {"id": agreed.product_id, "name": agreed.product_name, "base_unit": agreed.base_unit},
        "basis": BASIS,
        "agreed": {"unit_price_per_base_krw": _money(result.agreed_per_base), "order_no": agreed.order_no,
                   "ordered_at": agreed.ordered_at.isoformat()},
        "baseline": None if card.baseline is None else {
            "value": _money(card.baseline.value), "days_used": card.baseline.days_used,
            "days_requested": card.baseline.days_requested, "last_date": card.baseline.last_date.isoformat(),
            "enough": card.baseline.enough},
        "assessment": _assessment(card, result.tolerance_pct),
        "trend": [{"day": p.day.isoformat(), "baseline": _money(p.baseline), "deviation_pct": _pct(p.deviation)} for p in card.trend],
        "market": _market(card, link),
        "unknown": list(card.unknown),
        "note": card.note,
    }


def _assessment(card, tolerance_pct: Decimal | None) -> dict | None:
    if card.assessment is None:
        return None
    a = card.assessment
    return {"verdict": a.verdict.value, "verdict_label": _VERDICT_LABEL[a.verdict], "deviation_pct": _pct(a.deviation),
            "low": _money(a.low), "high": _money(a.high), "tolerance_pct": str(tolerance_pct)}


def _market(card, link) -> dict:
    """시세 값은 시세 단위 그대로(원문 근거)다. 받은 시각과 읽음·내용 없음·못 읽음을 함께 준다(FR-034)."""
    shown = card.shown
    return {
        "status": shown.kind.value, "status_label": _STATUS_LABEL[shown.kind], "message": shown.message,
        "value": None if shown.value is None else str(shown.value), "as_of": None if shown.as_of is None else shown.as_of.isoformat(),
        "fetched_at": None if shown.fetched_at is None else shown.fetched_at.isoformat(),
        "source": None if link is None else link.source, "unit": None if link is None else link.market_unit}
