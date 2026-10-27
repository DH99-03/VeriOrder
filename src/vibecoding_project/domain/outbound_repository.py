from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from vibecoding_project.domain.outbound import OutboundMail


class OutboundRepository(Protocol):
    """승인 대기 메일(ERD outbound_mails) 저장소. 실제 DB 어댑터(조각 22)는 이 약속을 지킨다."""

    def add(self, mail: "OutboundMail") -> None: ...

    def get(self, outbound_id: str) -> "OutboundMail":
        """없으면 KeyError."""
        ...

    def pending(self) -> "list[OutboundMail]":
        """승인 대기 중인 메일을 만든 순서대로."""
        ...

    def save(self, before: "OutboundMail", after: "OutboundMail") -> None:
        """읽을 때와 상태가 달라졌으면 ConcurrentChangeError."""
        ...
