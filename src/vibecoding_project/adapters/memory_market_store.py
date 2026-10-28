from datetime import datetime, timezone

from vibecoding_project.domain.market import MarketReading, ReadStatus, StoredReading


class MemoryMarketStore:
    """시험·시연용 메모리 시세 저장소. DB 함수 upsert_market_reading과 같은 규칙을 지킨다."""

    def __init__(self, now=lambda: datetime.now(timezone.utc)) -> None:
        self._now = now
        self._rows: dict[tuple[str, str, object], StoredReading] = {}

    def save(self, reading: MarketReading) -> StoredReading:
        key = (reading.source, reading.item_code, reading.as_of)
        old = self._rows.get(key)
        # 못 읽음·내용 없음은 이미 읽은 값을 지우지 못한다
        if old and old.reading.status is ReadStatus.READ and reading.status is not ReadStatus.READ:
            return old
        stored = StoredReading(reading, self._now())
        self._rows[key] = stored
        return stored

    def history(self, source: str, item_code: str) -> list[StoredReading]:
        return sorted((s for (src, code, _), s in self._rows.items() if src == source and code == item_code),
                      key=lambda s: s.reading.as_of)
