from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from vibecoding_project.domain.mail import ParsedMail
from vibecoding_project.domain.request import AiStage, IntakeRequest, RequestStatus

DUPLICATE_NOTICE = "이미 접수된 메일입니다. 새 접수 건을 만들지 않았습니다."


class DuplicateMessageError(Exception):
    """같은 Message-ID가 이미 저장되어 있다(동시에 들어온 요청 포함)."""


class IntakeRepository(Protocol):
    def find_by_message_id(self, message_id: str) -> IntakeRequest | None: ...

    def add(self, request: IntakeRequest) -> None:
        """같은 Message-ID가 이미 있으면 DuplicateMessageError를 낸다."""
        ...


@dataclass(frozen=True)
class IntakeResult:
    request: IntakeRequest
    duplicate: bool
    notice: str = ""


def receive_mail(
    raw_eml: bytes,
    repo: IntakeRepository,
    *,
    now: datetime,
    new_id: Callable[[], str],
    parse: Callable[[bytes], ParsedMail],
) -> IntakeResult:
    """메일을 읽어 접수 건('신청')을 만든다. 같은 Message-ID는 새로 만들지 않는다.

    시각과 번호는 밖에서 넣어 같은 입력이면 같은 결과가 나오게 한다.
    읽을 수 없는 메일은 parse가 낸 오류가 그대로 올라가고 아무것도 저장하지 않는다.
    """
    mail = parse(raw_eml)
    existing = repo.find_by_message_id(mail.message_id)
    if existing is not None:
        return IntakeResult(existing, duplicate=True, notice=DUPLICATE_NOTICE)
    request = IntakeRequest(
        request_id=new_id(),
        message_id=mail.message_id,
        sender_address=mail.sender_address,
        subject=mail.subject,
        accepted_at=now,
        status=RequestStatus.APPLIED,
        ai_stage=AiStage.CLASSIFIED,
        raw_eml=raw_eml,
        mail_date=mail.mail_date,
    )
    try:
        repo.add(request)
    except DuplicateMessageError:
        # 조회 직후 다른 요청이 먼저 저장한 경우
        winner = repo.find_by_message_id(mail.message_id)
        if winner is None:
            raise
        return IntakeResult(winner, duplicate=True, notice=DUPLICATE_NOTICE)
    return IntakeResult(request, duplicate=False)
