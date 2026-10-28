from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from vibecoding_project.domain.mail import ParsedMail
from vibecoding_project.domain.mail_triage import MailRejected, reject_reasons
from vibecoding_project.domain.request import AiStage, IntakeRequest, RequestStatus
from vibecoding_project.domain.request_repository import DuplicateMessageError, RequestRepository

DUPLICATE_NOTICE = "이미 접수된 메일입니다. 새 접수 건을 만들지 않았습니다."


class ForeignMailError(Exception):
    """같은 Message-ID를 다른 담당자가 이미 접수했다. 그 건의 내용은 알리지 않는다(개별 접수함)."""


@dataclass(frozen=True)
class IntakeResult:
    request: IntakeRequest
    duplicate: bool
    notice: str = ""


def receive_mail(
    raw_eml: bytes,
    repo: RequestRepository,
    *,
    now: datetime,
    new_id: Callable[[], str],
    parse: Callable[[bytes], ParsedMail],
    owner_id: str,
    trusted_senders: frozenset[str] = frozenset(),
) -> IntakeResult:
    """메일을 읽어 접수 건('신청')을 만든다. 같은 Message-ID는 새로 만들지 않는다.

    시각과 번호는 밖에서 넣어 같은 입력이면 같은 결과가 나오게 한다.
    읽을 수 없는 메일은 parse가 낸 오류가 그대로 올라가고 아무것도 저장하지 않는다.
    주문 처리 대상이 아닌 메일(광고·자동 발송, 링크, 개인정보)은 MailRejected를 내고 아무것도 저장하지 않는다.
    trusted_senders(등록된 거래처 발신 주소)가 보낸 메일은 자기 회사 사이트 링크를 허용한다.
    접수 건은 owner_id(접수한 담당자)의 것이다. 같은 메일을 다른 담당자가 이미 접수했으면 ForeignMailError.
    """
    mail = parse(raw_eml)
    existing = repo.find_by_message_id(mail.message_id)
    if existing is not None:
        return _duplicate(existing, owner_id)
    # 주문 처리 대상이 아닌 메일(광고, 링크, 개인정보)은 저장하기 전에 거른다. 저장도 외부 모델 호출도 하지 않는다
    reasons = reject_reasons(mail, trusted_senders)
    if reasons:
        raise MailRejected(reasons)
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
        in_reply_to=mail.in_reply_to,
        body_text=mail.body_text,
        owner_id=owner_id,
    )
    try:
        repo.add(request, at=now)
    except DuplicateMessageError:
        # 조회 직후 다른 요청이 먼저 저장한 경우
        winner = repo.find_by_message_id(mail.message_id)
        if winner is None:
            raise
        return _duplicate(winner, owner_id)
    return IntakeResult(request, duplicate=False)


def _duplicate(existing: IntakeRequest, owner_id: str) -> IntakeResult:
    if existing.owner_id is not None and existing.owner_id != owner_id:
        raise ForeignMailError(
            "이 메일은 접수하지 못했습니다. 원인: 같은 메일을 다른 담당자가 이미 접수했습니다. "
            "해결: 담당자끼리 확인해 주세요."
        )
    return IntakeResult(existing, duplicate=True, notice=DUPLICATE_NOTICE)
