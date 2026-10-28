from collections.abc import Callable, Sequence
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from vibecoding_project.adapters.http_json import HttpGet, get_json
from vibecoding_project.domain.market import MarketReading, ReadStatus
from vibecoding_project.domain.market_collect import SourceError, Target

FRANKFURTER_URL = "https://api.frankfurter.dev/v2/rates?base=USD&quotes=KRW"
METALCHARTS_URL = "https://api.metalcharts.org/v1/prices"
METALCHARTS_HISTORY_URL = "https://api.metalcharts.org/v1/history"
HTTP_ERRORS = {401: "키가 맞지 않습니다", 403: "접근이 거부되었습니다", 429: "호출 한도를 넘었습니다", 422: "요청 형식이 맞지 않습니다"}


def _number(value: Any) -> Decimal:
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        raise SourceError("값 형식이 맞지 않습니다") from None
    if number <= 0:
        raise SourceError("값이 0 이하입니다")
    return number


def _get(http_get: HttpGet, url: str, headers: dict[str, str]) -> Any:
    try:
        status, body = http_get(url, headers)
    except OSError:
        raise SourceError("연결하지 못했습니다") from None
    if status in HTTP_ERRORS:
        raise SourceError(HTTP_ERRORS[status])
    if status != 200 or body is None:
        raise SourceError("서버 응답을 읽지 못했습니다")
    return body


class FrankfurterSource:
    """환율(USD→KRW, v2). 기준일(date)은 요청한 날과 다를 수 있어 as_of로 따로 저장한다."""

    name = "frankfurter"

    def __init__(self, http_get: HttpGet = get_json, *, days: int | None = None,
                 today: Callable[[], date] = date.today) -> None:
        self._get, self._days, self._today = http_get, days, today

    def targets(self) -> Sequence[Target]:
        return [Target("USD/KRW", "KRW")]

    def _url(self) -> str:
        if self._days is None:
            return FRANKFURTER_URL  # 최신 값 하나
        end = self._today()
        return f"{FRANKFURTER_URL}&from={end - timedelta(days=self._days)}&to={end}"  # 과거 채우기: 기간의 하루하루

    def fetch(self, target: Target) -> Sequence[MarketReading]:
        body = _get(self._get, self._url(), {})
        if not isinstance(body, list):
            raise SourceError("응답 모양이 다릅니다")
        rows = [r for r in body if isinstance(r, dict) and r.get("quote") == "KRW"]
        try:
            return [MarketReading(self.name, target.item_code, date.fromisoformat(r["date"]), ReadStatus.READ,
                                  _number(r.get("rate")), target.unit, None) for r in rows]
        except (KeyError, ValueError):
            raise SourceError("날짜 형식이 맞지 않습니다") from None


class MetalchartsSource:
    """금속 선물가. 호출 한 번에 13종이 오므로 한 번 받은 응답을 재사용한다(월 200회 한도)."""

    name = "metalcharts"

    def __init__(self, api_key: str, codes: Sequence[str] = ("HG", "ALI"), http_get: HttpGet = get_json) -> None:
        self._key, self._codes, self._get = api_key, tuple(codes), http_get
        self._body: Any = None

    def targets(self) -> Sequence[Target]:
        return [Target(code, "") for code in self._codes]

    def fetch(self, target: Target) -> Sequence[MarketReading]:
        if self._body is None:
            self._body = _get(self._get, METALCHARTS_URL, {"Authorization": f"Bearer {self._key}"})
        data = self._body.get("data") if isinstance(self._body, dict) else None
        item = data.get(target.item_code) if isinstance(data, dict) else None
        if not isinstance(item, dict):
            return []
        try:
            as_of = date.fromisoformat(str(item["timestamp"])[:10])
        except (KeyError, ValueError):
            raise SourceError("시각 형식이 맞지 않습니다") from None
        unit = f"{item.get('currency', 'USD')}/{item.get('unit', '')}"  # 구리는 lb, 알루미늄은 mt로 단위가 다르다
        raw = {"stale": bool(item.get("stale")), "exchange": item.get("exchange")}  # 오래된 값은 화면이 구분한다(B7)
        return [MarketReading(self.name, target.item_code, as_of, ReadStatus.READ, _number(item.get("price")), unit, raw)]


class MetalchartsHistorySource:
    """금속 일별 이력(과거 채우기용). 호출 한 번이 weight 2이고 금속마다 한 번 부른다(월 200 한도).

    무료 계정은 30일(range=1M)까지 허용된다(사용량 조회의 maxHistoryDays로 확인). 종가를 값으로 쓴다.
    """

    name = "metalcharts"

    def __init__(self, api_key: str, codes: Sequence[str] = ("HG", "ALI"), *, range_: str = "1M",
                 http_get: HttpGet = get_json) -> None:
        self._key, self._codes, self._range, self._get = api_key, tuple(codes), range_, http_get

    def targets(self) -> Sequence[Target]:
        return [Target(code, "") for code in self._codes]

    def fetch(self, target: Target) -> Sequence[MarketReading]:
        url = f"{METALCHARTS_HISTORY_URL}/{target.item_code}?range={self._range}&interval=1d"
        body = _get(self._get, url, {"Authorization": f"Bearer {self._key}"})
        bars = body.get("data") if isinstance(body, dict) else None
        if not isinstance(bars, list):
            raise SourceError("응답 모양이 다릅니다")
        unit = f"{body.get('currency', 'USD')}/{body.get('unit', '')}"  # 구리는 lb, 알루미늄은 mt
        try:
            return [MarketReading(self.name, target.item_code, date.fromisoformat(str(bar["timestamp"])[:10]),
                                  ReadStatus.READ, _number(bar.get("close", bar.get("price"))), unit,
                                  {"stale": False, "exchange": body.get("exchange")}) for bar in bars]
        except (KeyError, ValueError, TypeError):
            raise SourceError("이력 줄의 모양이 맞지 않습니다") from None
