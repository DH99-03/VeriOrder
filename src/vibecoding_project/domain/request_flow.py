from dataclasses import dataclass, replace
from datetime import datetime
from typing import Protocol

from vibecoding_project.domain.request import IntakeRequest, RequestStatus
from vibecoding_project.domain.roles import Actor, Role

S = RequestStatus
# (지금 상태, 다음 상태) → 바꿀 수 있는 역할. spec 3-5 전이표. 이 표에 없는 변경은 모두 거부한다.
_ALLOWED: dict[tuple[S, S], set[Role]] = {
    (S.APPLIED, S.APPROVED): {Role.GENERAL},
    (S.APPLIED, S.REJECTED): {Role.GENERAL},
    (S.APPROVED, S.PROCESSING): {Role.SYSTEM},
    (S.PROCESSING, S.COMPLETED): {Role.SYSTEM},
}
_CLOSED = {S.REJECTED, S.COMPLETED}


class TransitionError(ValueError):
    """위치(요청)·원인·해결 힌트를 담은 상태 변경 거부."""


class ConcurrentChangeError(Exception):
    """읽은 뒤 다른 사람이 먼저 바꿨다. 다시 읽고 판단해야 한다."""


@dataclass(frozen=True)
class HistoryEntry:
    request_id: str
    from_status: RequestStatus | None
    to_status: RequestStatus
    actor_id: str
    actor_role: Role
    at: datetime
    note: str = ""


@dataclass(frozen=True)
class TransitionResult:
    request: IntakeRequest
    entry: HistoryEntry


class RequestStore(Protocol):
    def get(self, request_id: str) -> IntakeRequest: ...

    def save_transition(
        self, before: IntakeRequest, after: IntakeRequest, entry: HistoryEntry
    ) -> None:
        """before가 저장된 값과 다르면 ConcurrentChangeError. 기록은 추가만 한다."""
        ...


def transition(
    request: IntakeRequest,
    to_status: RequestStatus,
    *,
    actor: Actor,
    at: datetime,
    reason: str | None = None,
    order_number: str | None = None,
) -> TransitionResult:
    changes = _check_rules(request, to_status, actor, reason, order_number)
    entry = HistoryEntry(
        request.request_id, request.status, to_status, actor.user_id, actor.role, at, (reason or "").strip()
    )
    return TransitionResult(replace(request, **changes), entry)


def _check_rules(
    request: IntakeRequest,
    to_status: RequestStatus,
    actor: Actor,
    reason: str | None,
    order_number: str | None,
) -> dict:
    """규칙을 어기면 TransitionError. 통과하면 요청에 반영할 변경 값을 돌려준다."""
    where = f"요청 {request.request_id}의 상태 변경({request.status.label}→{to_status.label})"
    if request.status in _CLOSED:
        raise TransitionError(
            f"{where}을 거부했습니다. 원인: {request.status.label}된 요청은 다시 열 수 없습니다. "
            "해결: 새로 신청해 주세요."
        )
    allowed_roles = _ALLOWED.get((request.status, to_status))
    if allowed_roles is None:
        raise TransitionError(
            f"{where}을 거부했습니다. 원인: 정해진 순서가 아닙니다"
            "(신청→승인·반려, 승인→처리 중, 처리 중→완료). 해결: 순서대로 진행해 주세요."
        )
    if actor.role not in allowed_roles:
        raise TransitionError(
            f"{where}을 거부했습니다. 원인: {actor.role.label} 역할은 이 변경을 할 권한이 없습니다. "
            "해결: 영업지원팀(일반) 계정으로 진행해 주세요."
        )
    changes: dict = {"status": to_status}
    if to_status is S.REJECTED and not (reason and reason.strip()):
        raise TransitionError(f"{where}을 거부했습니다. 원인: 반려 사유가 없습니다. 해결: 사유를 적어 주세요.")
    if to_status is S.COMPLETED:
        if not (order_number and order_number.strip()):
            raise TransitionError(
                f"{where}을 거부했습니다. 원인: 주문 번호가 없습니다(결과 없이 완료할 수 없음). "
                "해결: 등록이 끝나 주문 번호가 생긴 뒤 완료해 주세요."
            )
        changes["order_number"] = order_number.strip()
    return changes


def record_processing_failure(
    request: IntakeRequest, *, actor: Actor, at: datetime, reason: str
) -> TransitionResult:
    """처리 중 등록이 실패해도 상태는 그대로 두고 사유만 기록한다(재시도 가능, spec Q-2)."""
    if request.status is not S.PROCESSING or not reason.strip():
        raise TransitionError(
            f"요청 {request.request_id}의 실패 기록을 거부했습니다. "
            "원인: '처리 중'이 아니거나 실패 사유가 없습니다. 해결: 처리 중인 요청에 사유와 함께 기록해 주세요."
        )
    entry = HistoryEntry(
        request.request_id, S.PROCESSING, S.PROCESSING, actor.user_id, actor.role, at, reason.strip()
    )
    return TransitionResult(request, entry)


def change_status(
    store: RequestStore,
    request_id: str,
    to_status: RequestStatus,
    *,
    actor: Actor,
    at: datetime,
    reason: str | None = None,
    order_number: str | None = None,
) -> TransitionResult:
    current = store.get(request_id)
    result = transition(
        current, to_status, actor=actor, at=at, reason=reason, order_number=order_number
    )
    store.save_transition(current, result.request, result.entry)
    return result
