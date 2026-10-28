"""챗봇이 바깥에 요구하는 것(약속). 구현은 어댑터가 하고 도메인은 모델·DB·프레임워크를 모른다."""

from collections.abc import Sequence
from typing import Protocol

from vibecoding_project.domain.chat import AgreementFact, AgreementKind, ChatTurn, Classification


class ClassifierUnavailableError(RuntimeError):
    """AI 모델에 연결할 수 없거나 시간이 초과되어 질문을 분류하지 못했다."""


class QuestionClassifier(Protocol):
    def classify(self, question: str, history: Sequence[ChatTurn]) -> Classification:
        """질문의 종류와 거래처·품목·종류(질문에 적힌 글자 그대로)를 뽑는다. 실패하면 ClassifierUnavailableError."""
        ...


class AgreementReader(Protocol):
    """합의 사실 읽기. 로그인한 사용자의 권한으로 읽으므로 본인이 기록한 것만 돌려준다(개별 접수함)."""

    def current(self, customer_id: str, product_id: str | None, kind: AgreementKind) -> AgreementFact | None: ...

    def superseded(self, customer_id: str, product_id: str | None, kind: AgreementKind) -> tuple[AgreementFact, ...]:
        """대체된 이전 값을 새것부터."""
        ...
