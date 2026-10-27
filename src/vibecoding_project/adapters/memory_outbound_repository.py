from vibecoding_project.domain.outbound import OutboundMail, OutboundStatus
from vibecoding_project.domain.request_flow import ConcurrentChangeError


class MemoryOutboundRepository:
    """시험·시연용 메모리 저장소. 실제 DB 어댑터(조각 22)는 같은 약속(OutboundRepository)을 지킨다."""

    def __init__(self) -> None:
        self._mails: dict[str, OutboundMail] = {}  # 넣은 순서가 만든 순서

    def add(self, mail: OutboundMail) -> None:
        if mail.outbound_id in self._mails:
            raise ValueError(f"메일 id가 겹칩니다: {mail.outbound_id}")
        self._mails[mail.outbound_id] = mail

    def get(self, outbound_id: str) -> OutboundMail:
        return self._mails[outbound_id]

    def all(self) -> list[OutboundMail]:
        return list(self._mails.values())

    def pending(self) -> list[OutboundMail]:
        return [m for m in self._mails.values() if m.status is OutboundStatus.PENDING]

    def save(self, before: OutboundMail, after: OutboundMail) -> None:
        if self._mails[before.outbound_id].status != before.status:
            raise ConcurrentChangeError(
                f"메일 {before.outbound_id}가 읽은 뒤에 다른 사람에 의해 바뀌었습니다. 다시 열어 확인해 주세요."
            )
        self._mails[after.outbound_id] = after
