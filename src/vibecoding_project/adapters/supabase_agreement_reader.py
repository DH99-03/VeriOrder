from datetime import date, datetime
from decimal import Decimal

from vibecoding_project.adapters.supabase_rest import SupabaseRest
from vibecoding_project.domain.chat import AgreementFact, AgreementKind


class SupabaseAgreementReader:
    """AgreementReader의 DB 구현. **로그인한 사용자의 토큰으로 만든 클라이언트를 받는다.**

    DB의 행 단위 권한(agreements_read)이 본인이 기록한 합의만 보이게 막으므로, 코드에서 소유자를 빠뜨려도 남의 합의는 읽히지 않는다.
    쓰는 메서드가 없다(읽기만)."""

    def __init__(self, rest: SupabaseRest) -> None:
        self._rest = rest

    def current(self, customer_id: str, product_id: str | None, kind: AgreementKind) -> AgreementFact | None:
        rows = self._rows(customer_id, product_id, kind, "current", limit="1")
        return _fact(rows[0]) if rows else None

    def superseded(self, customer_id: str, product_id: str | None, kind: AgreementKind) -> tuple[AgreementFact, ...]:
        return tuple(_fact(row) for row in self._rows(customer_id, product_id, kind, "superseded"))

    def _rows(self, customer_id: str, product_id: str | None, kind: AgreementKind, state: str, **extra: str) -> list[dict]:
        return self._rest.select(
            "agreements", customer_id=f"eq.{customer_id}", product_id="is.null" if product_id is None else f"eq.{product_id}",
            kind=f"eq.{kind.value}", state=f"eq.{state}", order="created_at.desc", **extra)


def _fact(row: dict) -> AgreementFact:
    number, day, effective = row.get("value_number"), row.get("value_date"), row.get("effective_from")
    return AgreementFact(
        agreement_id=row["id"], customer_id=row["customer_id"], product_id=row.get("product_id"), kind=AgreementKind(row["kind"]),
        value_number=None if number is None else Decimal(str(number)), value_date=None if day is None else date.fromisoformat(day),
        unit=row.get("unit"), currency=row.get("currency"), summary=row["summary"], state=row["state"],
        source_mail_id=row["source_mail_id"], request_id=row.get("request_id"),
        effective_from=None if effective is None else date.fromisoformat(effective),
        recorded_at=None if row.get("created_at") is None else datetime.fromisoformat(row["created_at"]))
