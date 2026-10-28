from datetime import date, datetime
from decimal import Decimal

from vibecoding_project.adapters.supabase_rest import SupabaseRest
from vibecoding_project.domain.market import MarketReading, ReadStatus, StoredReading


class SupabaseMarketStore:
    """market_readings 저장소. 저장은 DB 함수 upsert_market_reading(서버 키 전용)이 규칙을 지킨다."""

    def __init__(self, rest: SupabaseRest) -> None:
        self._rest = rest

    def save(self, reading: MarketReading) -> StoredReading:
        row = self._rest.rpc("upsert_market_reading", {
            "p_source": reading.source, "p_item_code": reading.item_code, "p_as_of": reading.as_of.isoformat(),
            "p_status": reading.status.value, "p_value": None if reading.value is None else str(reading.value),
            "p_unit": reading.unit, "p_raw": reading.raw})
        return _stored(row[0] if isinstance(row, list) else row)

    def history(self, source: str, item_code: str) -> list[StoredReading]:
        rows = self._rest.select("market_readings", source=f"eq.{source}", item_code=f"eq.{item_code}", order="as_of.asc")
        return [_stored(r) for r in rows]


def _stored(row: dict) -> StoredReading:
    value = row.get("value")
    reading = MarketReading(row["source"], row["item_code"], date.fromisoformat(row["as_of"]), ReadStatus(row["status"]),
                            None if value is None else Decimal(str(value)), row["unit"], row.get("raw"))
    return StoredReading(reading, datetime.fromisoformat(row["fetched_at"]))
