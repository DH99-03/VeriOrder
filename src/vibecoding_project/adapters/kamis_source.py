import time
import urllib.parse
from collections.abc import Callable, Sequence
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from vibecoding_project.adapters.http_json import HttpGet, get_json
from vibecoding_project.domain.market import MarketReading, ReadStatus
from vibecoding_project.domain.market_collect import SourceError, Target

URL = "https://www.kamis.or.kr/service/price/xml.do"
# 도매 가격을 고를 수 있는 지역 다섯 곳(문서). 응답의 지역명(countyname)과 맞춰 시장 줄만 고른다
REGION_NAMES = {"1101": "서울", "2100": "부산", "2200": "대구", "2401": "광주", "2501": "대전"}
RESULT_ERRORS = {"200": "요청 변수가 맞지 않습니다", "900": "인증에 실패했습니다"}
UNIT = "원/kg"  # p_convert_kg_yn=Y로 받으면 1kg 단위다(시험으로 확인, 해석은 추정)


class KamisSource:
    """KAMIS 일별 품목별 도매 가격(16번). item_code는 '품목코드:품종코드:등급코드'다."""

    name = "kamis"

    def __init__(self, items: Sequence[Target], cert_key: str, cert_id: str, *, region: str = "1101", days: int = 7,
                 preferred_market: str = "가락도매", http_get: HttpGet = get_json,
                 today: Callable[[], date] = date.today, retries: int = 1,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        if region not in REGION_NAMES:
            raise ValueError(f"도매 지역 코드가 아닙니다: {region}")
        self._items, self._key, self._id = items, cert_key, cert_id
        self._region, self._days, self._preferred = region, days, preferred_market
        self._get, self._today, self._retries, self._sleep = http_get, today, retries, sleep

    def targets(self) -> Sequence[Target]:
        return self._items

    def fetch(self, target: Target) -> Sequence[MarketReading]:
        body = self._call(target.item_code)
        code, rows = _result_code(body), _rows(body)
        if code == "001":
            return []
        if code in RESULT_ERRORS:
            raise SourceError(RESULT_ERRORS[code])
        if code != "000":
            raise SourceError("알 수 없는 응답입니다")
        return self._readings(target, rows)

    def _call(self, item_code: str) -> Any:
        item, kind, rank = item_code.split(":")
        end = self._today()
        query = urllib.parse.urlencode({
            "action": "periodWholesaleProductList", "p_cert_key": self._key, "p_cert_id": self._id, "p_returntype": "json",
            "p_startday": str(end - timedelta(days=self._days)), "p_endday": str(end), "p_countrycode": self._region,
            "p_itemcode": item, "p_kindcode": kind, "p_productrankcode": rank, "p_convert_kg_yn": "Y"})
        for attempt in range(self._retries + 1):
            last = attempt == self._retries
            try:
                status, body = self._get(f"{URL}?{query}", {})
            except OSError:
                # 서버가 몇 초~1분씩 늦어지는 일이 있어(2026-10-28 시험) 바로 실패로 기록하지 않고 다시 시도한다
                if last:
                    raise SourceError("연결하지 못했습니다") from None  # 오류 문구에 요청 주소(키 포함)가 섞이지 않게 원인을 버린다
            else:
                if status == 200 and body is not None:
                    return body
                if last or status < 500:
                    raise SourceError("서버 응답을 읽지 못했습니다")
            self._sleep(2 * (attempt + 1))
        raise SourceError("서버 응답을 읽지 못했습니다")  # 도달하지 않는다(마지막 시도에서 반드시 반환하거나 예외)

    def _readings(self, target: Target, rows: list[dict]) -> list[MarketReading]:
        # 응답에는 시장 줄 말고 '평균', '평년' 줄도 섞여 온다. 선택한 지역의 시장 줄만 쓴다
        market_rows = [r for r in rows if r.get("marketname") and r.get("countyname") == REGION_NAMES[self._region]]
        by_day: dict[date, dict] = {}
        for row in market_rows:
            day = _day(row)
            if day is None:
                continue
            # 같은 날에 시장이 여럿이면 대표 시장을 우선하고, 없으면 먼저 온 줄을 쓴다
            if day not in by_day or (row["marketname"] == self._preferred and by_day[day]["marketname"] != self._preferred):
                by_day[day] = row
        return [_reading(target, day, row) for day, row in sorted(by_day.items())]


def _result_code(body: Any) -> str | None:
    data = body.get("data") if isinstance(body, dict) else None
    if isinstance(data, dict):
        return data.get("error_code")
    if isinstance(data, list) and data and isinstance(data[0], str):
        return data[0]  # 자료 없음 응답의 모양은 아직 못 받아 봤다(미확인). 문자열 목록이면 첫 값을 코드로 본다
    return data if isinstance(data, str) else None


def _rows(body: Any) -> list[dict]:
    data = body.get("data") if isinstance(body, dict) else None
    items = data.get("item") if isinstance(data, dict) else None
    return [r for r in items if isinstance(r, dict)] if isinstance(items, list) else []


def _day(row: dict) -> date | None:
    try:
        month, day = str(row["regday"]).split("/")
        return date(int(row["yyyy"]), int(month), int(day))
    except (KeyError, ValueError):
        return None


def _reading(target: Target, day: date, row: dict) -> MarketReading:
    raw = {"market": row.get("marketname"), "kind": row.get("kindname")}  # 응답 원문은 키가 되돌아와 저장하지 않는다
    try:
        price = Decimal(str(row.get("price")).replace(",", ""))
    except InvalidOperation:
        price = Decimal(0)
    if price <= 0:
        return MarketReading("kamis", target.item_code, day, ReadStatus.FAILED, None, target.unit,
                             {**raw, "reason": "가격 형식 오류"})
    return MarketReading("kamis", target.item_code, day, ReadStatus.READ, price, target.unit, raw)
