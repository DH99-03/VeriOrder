"""합의 조회기 여러 개를 하나로 묶는다. 저장한 합의와 승인한 주문 중 더 나중에 기록된 값이 현재 값이다."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime, timezone

from vibecoding_project.domain.chat import AgreementFact, AgreementKind
from vibecoding_project.domain.chat_ports import AgreementReader

_OLDEST = datetime.min.replace(tzinfo=timezone.utc)


class NewestFirstReader:
    """AgreementReader를 묶은 AgreementReader. 기록 시각이 없는 값은 가장 오래된 것으로 본다."""

    def __init__(self, readers: Sequence[AgreementReader]) -> None:
        self._readers = tuple(readers)

    def current(self, customer_id: str, product_id: str | None, kind: AgreementKind) -> AgreementFact | None:
        found = [fact for fact in (r.current(customer_id, product_id, kind) for r in self._readers) if fact is not None]
        return max(found, key=_recorded, default=None)

    def superseded(self, customer_id: str, product_id: str | None, kind: AgreementKind) -> tuple[AgreementFact, ...]:
        chosen = self.current(customer_id, product_id, kind)
        older: list[AgreementFact] = []
        for reader in self._readers:
            current = reader.current(customer_id, product_id, kind)
            if current is not None and current is not chosen:
                older.append(replace(current, state="superseded"))  # 더 새 값이 있어 이 값은 이전 값이 된다
            older.extend(reader.superseded(customer_id, product_id, kind))
        return tuple(sorted(older, key=_recorded, reverse=True))


def _recorded(fact: AgreementFact) -> datetime:
    return fact.recorded_at or _OLDEST
