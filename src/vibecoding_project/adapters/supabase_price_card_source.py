from datetime import datetime
from decimal import Decimal

from vibecoding_project.adapters.supabase_market_store import SupabaseMarketStore
from vibecoding_project.adapters.supabase_rest import SupabaseRest
from vibecoding_project.domain.market import StoredReading
from vibecoding_project.domain.price_card_lookup import AgreedPrice, CardSettings, MarketLink


def _decimal(value) -> Decimal | None:
    return None if value is None else Decimal(str(value))


class SupabasePriceCardSource:
    """단가 카드가 읽는 값. 합의 단가는 **사용자 토큰**으로 읽어 DB가 역할을 검사하고(price_card_view는 안에서 app_role()을 본다),
    회사 설정과 시세 연결·시세는 서버 키로 읽는다(역할은 서버 함수가 이미 확인했다)."""

    def __init__(self, view_rest: SupabaseRest, rest: SupabaseRest, store: SupabaseMarketStore) -> None:
        self._view, self._rest, self._store = view_rest, rest, store

    def latest_agreed(self, customer_id: str, product_id: str) -> AgreedPrice | None:
        rows = self._view.select("price_card_view", customer_id=f"eq.{customer_id}", product_id=f"eq.{product_id}",
                                 order="ordered_at.desc", limit="1")
        if not rows:
            return None
        row = rows[0]
        return AgreedPrice(
            row["customer_id"], row["customer_name"], row["product_id"], row["product_name"], row["base_unit"], row["order_no"],
            datetime.fromisoformat(row["ordered_at"]), _decimal(row.get("unit_price_krw")),
            _decimal(row.get("quantity")), _decimal(row.get("base_quantity")))  # quantity는 마이그레이션 17 전에는 뷰에 없다(None)

    def settings(self) -> CardSettings:
        rows = self._rest.select("company_settings", id="eq.1")
        row = rows[0] if rows else {}
        days = row.get("baseline_days")
        return CardSettings(_decimal(row.get("tolerance_pct")), None if days is None else int(days), row.get("market_adapter"))

    def market_link(self, product_id: str, adapter: str | None) -> MarketLink | None:
        filters = {"product_id": f"eq.{product_id}", "order": "source.asc,item_code.asc", "limit": "1"}
        if adapter:
            filters["source"] = f"eq.{adapter}"
        rows = self._rest.select("product_market_map", **filters)
        if not rows:
            return None
        row = rows[0]
        return MarketLink(row["source"], row["item_code"], row["market_unit"], Decimal(str(row["factor_to_base"])))

    def history(self, source: str, item_code: str) -> list[StoredReading]:
        return self._store.history(source, item_code)
