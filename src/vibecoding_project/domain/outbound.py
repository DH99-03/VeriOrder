"""거래처로 나가는 메일의 승인 대기함. 승인 전에는 발송 0건이다(FR-019, SC-007).

AI·챗봇이 만든 초안도 사람이 만든 것과 같이 '승인 대기'로만 시작한다. 승인된 상태로 만드는 길은 없다.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from enum import Enum
from typing import Protocol

from vibecoding_project.domain.outbound_repository import OutboundRepository
from vibecoding_project.domain.request import AiStage
from vibecoding_project.domain.request_repository import RequestRepository
from vibecoding_project.domain.roles import Actor, Role


class OutboundKind(str, Enum):
    """값은 ERD outbound_kind의 코드다."""

    QUESTION = "question"  # 질문 초안
    REPLY = "reply"


class OutboundStatus(str, Enum):
    """값은 ERD outbound_status의 코드다."""

    PENDING = "pending"  # 승인 대기
    APPROVED = "approved"
    SENT = "sent"
    FAILED = "failed"
    REJECTED = "rejected"

    @property
    def label(self) -> str:
        return _LABELS[self]


_LABELS = {
    OutboundStatus.PENDING: "승인 대기",
    OutboundStatus.APPROVED: "승인됨",
    OutboundStatus.SENT: "발송됨",
    OutboundStatus.FAILED: "발송 실패",
    OutboundStatus.REJECTED: "반려",
}


class OutboundError(ValueError):
    """위치(메일)·원인·해결 힌트를 담은 거부 사유."""


class MailSendError(Exception):
    """발송에 실패했다(서버 연결, 주소 오류 등). 메시지는 사유로 남는다."""


class MailSender(Protocol):
    def send(self, to_address: str, subject: str, body: str) -> None: ...


@dataclass(frozen=True)
class OutboundMail:
    outbound_id: str
    request_id: str
    kind: OutboundKind
    to_address: str
    subject: str
    body: str
    created_by: str  # 'ai', 'chatbot' 또는 사람 id
    status: OutboundStatus
    decided_by: str | None = None  # 승인 또는 반려한 사람(ERD approved_by)
    decided_at: datetime | None = None
    sent_at: datetime | None = None
    reason: str = ""  # 반려 사유 또는 발송 실패 사유(ERD failure_reason)


def queue_draft(
    repo: OutboundRepository,
    *,
    request_id: str,
    kind: OutboundKind,
    to_address: str,
    subject: str,
    body: str,
    created_by: str,
    new_id: Callable[[], str],
) -> OutboundMail:
    for name, value in (("받는 사람", to_address), ("본문", body), ("만든 사람", created_by)):
        if not value.strip():
            raise _error("초안", f"{name}이(가) 비어 있습니다", "비어 있는 칸을 확인해 주세요")
    mail = OutboundMail(new_id(), request_id, kind, to_address.strip(), subject, body, created_by, OutboundStatus.PENDING)
    repo.add(mail)
    return mail


def approve(
    repo: OutboundRepository, outbound_id: str, actor: Actor, at: datetime, *, subject: str | None = None, body: str | None = None
) -> OutboundMail:
    """보내기를 승인한다. subject·body를 주면 담당자가 마지막으로 다듬은 글이 그대로 남는다(비어 있으면 거부)."""
    mail = _pending_for_general(repo, outbound_id, actor, "승인")
    for name, value in (("제목", subject), ("본문", body)):
        if value is not None and not value.strip():
            raise _error(f"메일 {outbound_id}", f"{name}이(가) 비어 있습니다", f"{name}을(를) 적어 주세요")
    approved = replace(mail, status=OutboundStatus.APPROVED, decided_by=actor.user_id, decided_at=at,
                       subject=mail.subject if subject is None else subject, body=mail.body if body is None else body)
    repo.save(mail, approved)
    return approved


def reject(
    repo: OutboundRepository, outbound_id: str, actor: Actor, at: datetime, reason: str | None
) -> OutboundMail:
    mail = _pending_for_general(repo, outbound_id, actor, "반려")
    if not (reason and reason.strip()):
        raise _error(f"메일 {outbound_id}", "반려 사유가 없습니다", "사유를 적어 주세요")
    rejected = replace(mail, status=OutboundStatus.REJECTED, decided_by=actor.user_id, decided_at=at, reason=reason.strip())
    repo.save(mail, rejected)
    return rejected


def send_approved(
    repo: OutboundRepository,
    requests: RequestRepository,
    outbound_id: str,
    *,
    sender: MailSender,
    at: datetime,
) -> OutboundMail:
    """승인된 메일(또는 발송에 실패한 승인 메일의 재시도)만 보낸다. 승인 전·반려·이미 발송된 메일은 거부한다.

    발송에 실패해도 예외로 끊지 않고 '발송 실패'와 사유를 남긴다. 질문 메일을 보내면 요청의 AI 단계는
    '보완 질문 대기'가 된다. 한계: '발송 중' 상태가 ERD에 없어, 같은 메일을 두 곳에서 동시에 보내면
    중복 발송을 완전히 막지는 못한다(저장 때 상태 비교로 한 쪽만 남는다)."""
    mail = repo.get(outbound_id)
    if mail.status not in (OutboundStatus.APPROVED, OutboundStatus.FAILED):
        raise _error(
            f"메일 {outbound_id}",
            f"현재 상태가 '{mail.status.label}'입니다(승인된 메일만 보냅니다)",
            "승인 전 메일은 일반 역할이 승인한 뒤에 보낼 수 있습니다",
        )
    try:
        sender.send(mail.to_address, mail.subject, mail.body)
    except MailSendError as error:
        failed = replace(mail, status=OutboundStatus.FAILED, reason=str(error))
        repo.save(mail, failed)
        return failed
    sent = replace(mail, status=OutboundStatus.SENT, sent_at=at, reason="")
    repo.save(mail, sent)
    if mail.kind is OutboundKind.QUESTION:
        requests.update_ai_stage(mail.request_id, AiStage.WAITING_FOR_ANSWER)
    return sent


def _pending_for_general(repo: OutboundRepository, outbound_id: str, actor: Actor, action: str) -> OutboundMail:
    if actor.role is not Role.GENERAL:
        raise _error(
            f"메일 {outbound_id}",
            f"{actor.role.label} 역할은 {action}할 권한이 없습니다",
            "영업지원팀(일반) 계정으로 진행해 주세요",
        )
    mail = repo.get(outbound_id)
    if mail.status is not OutboundStatus.PENDING:
        raise _error(
            f"메일 {outbound_id}",
            f"현재 상태가 '{mail.status.label}'라 {action}할 수 없습니다(승인 대기 메일만)",
            "목록을 새로 고쳐 상태를 확인해 주세요",
        )
    return mail


def _error(where: str, cause: str, hint: str) -> OutboundError:
    return OutboundError(f"{where}을(를) 처리하지 못했습니다. 원인: {cause}. 해결: {hint}. 확인해 주세요.")
