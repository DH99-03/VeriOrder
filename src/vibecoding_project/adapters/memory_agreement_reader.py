from collections.abc import Sequence

from vibecoding_project.domain.chat import AgreementFact, AgreementKind


class MemoryAgreementReader:
    """시험·시연용 메모리 합의 읽기. 읽기만 있고 쓰는 메서드가 없다. 나중에 넣은 것이 더 새것이다."""

    def __init__(self, facts: Sequence[AgreementFact]) -> None:
        self._facts = list(facts)
        self.calls = 0

    def current(self, customer_id: str, product_id: str | None, kind: AgreementKind) -> AgreementFact | None:
        self.calls += 1
        return next((f for f in reversed(self._facts) if self._same(f, customer_id, product_id, kind) and f.state == "current"), None)

    def superseded(self, customer_id: str, product_id: str | None, kind: AgreementKind) -> tuple[AgreementFact, ...]:
        self.calls += 1
        return tuple(f for f in reversed(self._facts) if self._same(f, customer_id, product_id, kind) and f.state == "superseded")

    @staticmethod
    def _same(fact: AgreementFact, customer_id: str, product_id: str | None, kind: AgreementKind) -> bool:
        return (fact.customer_id, fact.product_id, fact.kind) == (customer_id, product_id, kind)
