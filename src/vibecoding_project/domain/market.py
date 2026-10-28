from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import Enum


class ReadStatus(str, Enum):
    """값은 ERD market_readings.status의 코드다. 읽음·내용 없음·못 읽음 세 경우(FR-034)."""

    READ = "read"
    EMPTY = "empty"
    FAILED = "failed"


class MarketValueError(ValueError):
    """시세 값이 규칙에 맞지 않는다(읽은 값이 없거나 0 이하)."""


@dataclass(frozen=True)
class MarketReading:
    """바깥에서 받은 값 한 줄. 출처와 상관없이 같은 모양이다(FR-035)."""

    source: str  # 'kamis', 'frankfurter', 'metalcharts'
    item_code: str  # 품목 또는 통화쌍 코드
    as_of: date  # 기준일. 요청한 날짜와 다를 수 있어 받은 시각과 따로 둔다
    status: ReadStatus
    value: Decimal | None
    unit: str
    raw: dict | None = None  # 확인용 일부만. 응답 원문에는 키가 들어 있을 수 있어 그대로 두지 않는다

    def __post_init__(self) -> None:
        # 0원이 "읽은 값"으로 보이면 "자료가 없음"과 구분되지 않아서 읽음에는 양수만 허용한다
        if self.status is ReadStatus.READ and (self.value is None or self.value <= 0):
            raise MarketValueError("읽은 값은 0보다 커야 합니다.")
        if self.status is not ReadStatus.READ and self.value is not None:
            raise MarketValueError("읽지 못했거나 내용이 없으면 값은 비어 있어야 합니다.")


@dataclass(frozen=True)
class StoredReading:
    """저장된 값. fetched_at은 우리가 받은 시각이다."""

    reading: MarketReading
    fetched_at: datetime


@dataclass(frozen=True)
class Shown:
    """화면에 보일 결과. kind마다 쓰는 칸이 다르다."""

    kind: ReadStatus
    value: Decimal | None  # READ: 최신 값, FAILED: 지난 값(없으면 None), EMPTY: 항상 None
    as_of: date | None
    fetched_at: datetime | None
    message: str


def describe(history: Sequence[StoredReading]) -> Shown:
    """한 품목의 저장된 줄들로 "지금 무엇을 보일지" 정한다. 줄이 없으면 내용 없음이다.

    기준은 "가장 최근에 받은 시도"(받은 시각)다. 실패·내용 없음 줄은 '오늘' 날짜로 남는데 바깥 서비스는 전날까지만 줄 때가
    많아서, 기준일이 가장 늦은 줄로 판단하면 나중에 수집이 성공해도 낡은 실패 표시가 계속 최신으로 남는다.
    """
    if not history:
        return Shown(ReadStatus.EMPTY, None, None, None, "자료가 없습니다")
    attempt = max(history, key=lambda s: (s.fetched_at, s.reading.as_of))
    reads = [s for s in history if s.reading.status is ReadStatus.READ]
    last_read = max(reads, key=lambda s: s.reading.as_of, default=None)
    if attempt.reading.status is ReadStatus.READ and last_read:
        return Shown(ReadStatus.READ, last_read.reading.value, last_read.reading.as_of, last_read.fetched_at, "")
    if attempt.reading.status is ReadStatus.EMPTY:
        return Shown(ReadStatus.EMPTY, None, None, None, "자료가 없습니다")
    if last_read is None:
        return Shown(ReadStatus.FAILED, None, None, attempt.fetched_at, "못 읽었습니다")
    return Shown(ReadStatus.FAILED, last_read.reading.value, last_read.reading.as_of,
                 last_read.fetched_at, "못 읽었습니다")
