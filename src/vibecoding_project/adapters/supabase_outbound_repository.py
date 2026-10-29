from datetime import datetime

from vibecoding_project.adapters.supabase_rw import SupabaseRw
from vibecoding_project.domain.outbound import OutboundKind, OutboundMail, OutboundStatus
from vibecoding_project.domain.request_flow import ConcurrentChangeError


class SupabaseOutboundRepository:
    """OutboundRepository의 DB 구현(outbound_mails).

    save는 '읽은 뒤 상태가 그대로일 때만' 바꾼다(조건부 PATCH). 반려 사유와 발송 실패 사유는 failure_reason 한 칸을 함께 쓴다."""

    def __init__(self, rest: SupabaseRw) -> None:
        self._rest = rest

    def add(self, mail: OutboundMail) -> None:
        self._rest.insert("outbound_mails", {
            "id": mail.outbound_id, "request_id": mail.request_id, "kind": mail.kind.value, "to_address": mail.to_address,
            "subject": mail.subject, "body": mail.body, "created_by": mail.created_by, "status": mail.status.value})

    def get(self, outbound_id: str) -> OutboundMail:
        rows = self._rest.select("outbound_mails", id=f"eq.{outbound_id}")
        if not rows:
            raise KeyError(outbound_id)
        return _mail(rows[0])

    def pending(self) -> list[OutboundMail]:
        rows = self._rest.select("outbound_mails", status=f"eq.{OutboundStatus.PENDING.value}", order="created_at.asc")
        return [_mail(r) for r in rows]

    def save(self, before: OutboundMail, after: OutboundMail) -> None:
        changed = self._rest.patch("outbound_mails", {
            "status": after.status.value, "subject": after.subject, "body": after.body, "approved_by": after.decided_by, "approved_at": _iso(after.decided_at),
            "sent_at": _iso(after.sent_at), "failure_reason": after.reason or None},
            id=f"eq.{before.outbound_id}", status=f"eq.{before.status.value}")
        if changed:
            return
        self.get(before.outbound_id)  # 없으면 KeyError
        raise ConcurrentChangeError(f"메일 {before.outbound_id}가 읽은 뒤에 다른 사람에 의해 바뀌었습니다. 다시 열어 확인해 주세요.")


def _iso(moment: datetime | None) -> str | None:
    if moment is None:
        return None
    if moment.tzinfo is None:
        raise ValueError("시각에 시간대가 없습니다. 시간대를 붙여 넘겨 주세요(예: tz=UTC).")
    return moment.isoformat()


def _moment(value: str | None) -> datetime | None:
    return None if value is None else datetime.fromisoformat(value)


def _mail(row: dict) -> OutboundMail:
    return OutboundMail(row["id"], row["request_id"], OutboundKind(row["kind"]), row["to_address"], row.get("subject") or "",
                        row["body"], row["created_by"], OutboundStatus(row["status"]), row.get("approved_by"),
                        _moment(row.get("approved_at")), _moment(row.get("sent_at")), row.get("failure_reason") or "")
