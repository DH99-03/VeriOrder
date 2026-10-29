from collections.abc import Callable
from datetime import datetime
from uuid import uuid4

from vibecoding_project.adapters.supabase_rest import SupabaseError
from vibecoding_project.adapters.supabase_rw import SupabaseRw
from vibecoding_project.domain.matching import normalize_key
from vibecoding_project.domain.request import AiStage, IntakeRequest, RequestStatus
from vibecoding_project.domain.request_flow import ConcurrentChangeError, HistoryEntry, TransitionError
from vibecoding_project.domain.request_repository import (
    AttachmentOutcome, DuplicateMessageError, ExtractionRecord)
from vibecoding_project.domain.roles import Role

_SELECT = "*,mail_messages!inner(*),orders(order_no),extractions(*)"
_RAW_BUCKET = "mail-raw"


class SupabaseRequestRepository:
    """RequestRepository의 DB 구현.

    접수는 원문(.eml)을 Storage에 먼저 올린 뒤 DB 함수 add_request가 메일과 요청을 한 거래로 저장한다(요청 기록 첫 줄은 트리거가 남긴다).
    상태 변경은 DB 함수 transition_request가 한다. 누가 바꾸는지는 넘겨받은 클라이언트의 키가 정한다
    (서버 키는 시스템, 사용자 토큰은 그 사람의 역할). 한계: 접수 때 같은 메일이 동시에 들어오면 쓰이지 않는 원문 파일이 남을 수 있다."""

    def __init__(self, rest: SupabaseRw, *, new_id: Callable[[], str] = lambda: str(uuid4())) -> None:
        self._rest, self._new_id = rest, new_id

    def find_by_message_id(self, message_id: str) -> IntakeRequest | None:
        return self._find(**{"mail_messages.message_id": f"eq.{message_id}"})

    def unprocessed(self, owner_id: str, limit: int) -> tuple[IntakeRequest, ...]:
        # 원문 파일 경로가 없는 건(지운 메일 등)은 다시 처리할 수 없다. 오래된 순으로 limit건만 읽으므로 이런 건이 앞자리를 차지해 뒤의 정상 건을 막지 않게 뺀다
        rows = self._rest.select("requests", select=_SELECT, owner_id=f"eq.{owner_id}", ai_stage="eq.classified", status="eq.requested",
                                 order="created_at.asc", limit=str(limit), **{"mail_messages.raw_path": "not.is.null"})
        return tuple(self._request(row) for row in rows)

    def get(self, request_id: str) -> IntakeRequest:
        found = self._find(id=f"eq.{request_id}")
        if found is None:
            raise KeyError(request_id)
        return found

    def add(self, request: IntakeRequest, *, at: datetime) -> None:
        if not request.owner_id:
            raise ValueError("접수한 담당자(owner_id)가 없습니다. 개별 접수함이라 접수 건에는 담당자가 반드시 있어야 합니다. 업로드한 사람 또는 Gmail을 연결한 사람의 id를 넣어 주세요.")
        mail_id = self._new_id()
        payload = {
            "request_id": request.request_id, "owner_id": request.owner_id, "mail_id": mail_id, "message_id": request.message_id,
            "source": request.source, "from_address": request.sender_address, "subject": request.subject,
            "in_reply_to": request.in_reply_to, "body_text": request.body_text, "raw_path": f"{mail_id}/original.eml",
            "received_at": _iso(request.mail_date), "accepted_at": _iso(request.accepted_at),
            "status": request.status.value, "ai_stage": request.ai_stage.value}
        self._rest.storage_upload(_RAW_BUCKET, payload["raw_path"], request.raw_eml, "message/rfc822")
        try:
            self._rest.rpc("add_request", {"p_request": payload})
        except SupabaseError as error:
            if error.reason == "duplicate_message":
                raise DuplicateMessageError(request.message_id) from error
            raise

    def find_by_po_number(self, sender_address: str, po_number: str) -> tuple[IntakeRequest, ...]:
        rows = self._rest.select("requests", select=_SELECT, **{"mail_messages.from_address": f"ilike.{sender_address.strip()}"})
        sender, wanted = normalize_key(sender_address), normalize_key(po_number)  # ilike는 범위만 좁히고 판단은 도메인과 같은 규칙으로
        found = []
        for row in rows:
            ok = sorted((e for e in row["extractions"] if e["status"] == "ok"), key=lambda e: e["created_at"])
            value = ok[-1]["raw_json"].get("po_number", {}).get("value") if ok else None
            if normalize_key(row["mail_messages"]["from_address"]) == sender and value and normalize_key(value) == wanted:
                found.append(self._request(row))
        return tuple(found)

    def history(self, request_id: str) -> tuple[HistoryEntry, ...]:
        rows = self._rest.select("request_events", request_id=f"eq.{request_id}", order="created_at.asc")
        return tuple(_entry(request_id, row) for row in rows)

    def save_transition(self, before: IntakeRequest, after: IntakeRequest, entry: HistoryEntry) -> None:
        try:
            if before.status is after.status:  # 처리 중 실패 기록(상태는 그대로, 사유만)
                self._rest.rpc("record_processing_failure", {"p_request_id": after.request_id, "p_reason": entry.note})
            else:
                self._rest.rpc("transition_request", {"p_request_id": after.request_id, "p_to": after.status.value,
                                                      "p_reason": entry.note or None})
        except SupabaseError as error:
            raise self._transition_error(before, error) from error

    def update_ai_stage(self, request_id: str, stage: AiStage) -> None:
        if not self._rest.patch("requests", {"ai_stage": stage.value}, id=f"eq.{request_id}"):
            raise KeyError(request_id)

    def save_extraction(self, request_id: str, record: ExtractionRecord) -> None:
        self._rest.insert("extractions", {"request_id": request_id, "raw_json": record.raw_json, "model": record.model_name,
                                          "status": record.status, "created_at": _iso(record.created_at)})

    def extractions(self, request_id: str) -> tuple[ExtractionRecord, ...]:
        rows = self._rest.select("extractions", request_id=f"eq.{request_id}", order="created_at.asc")
        return tuple(ExtractionRecord(datetime.fromisoformat(r["created_at"]), r.get("model") or "", r["status"], r["raw_json"])
                     for r in rows)

    def save_attachments(self, request_id: str, outcomes: tuple[AttachmentOutcome, ...]) -> None:
        mail_id = self._mail_id(request_id)
        self._rest.delete("mail_attachments", mail_message_id=f"eq.{mail_id}")
        if outcomes:
            self._rest.insert("mail_attachments", [
                {"mail_message_id": mail_id, "filename": o.filename, "mime_type": o.content_type or None,
                 "size_bytes": o.size_bytes, "readable": o.readable, "read_error": o.error or None} for o in outcomes])

    def attachments(self, request_id: str) -> tuple[AttachmentOutcome, ...]:
        rows = self._rest.select("mail_attachments", mail_message_id=f"eq.{self._mail_id(request_id)}", order="filename.asc")
        return tuple(AttachmentOutcome(r["filename"], r["readable"], r.get("read_error") or "", r.get("mime_type") or "",
                                       r.get("size_bytes")) for r in rows)

    def _find(self, **filters: str) -> IntakeRequest | None:
        rows = self._rest.select("requests", select=_SELECT, **filters)
        return self._request(rows[0]) if rows else None

    def _mail_id(self, request_id: str) -> str:
        rows = self._rest.select("requests", select="mail_message_id", id=f"eq.{request_id}")
        if not rows:
            raise KeyError(request_id)
        return rows[0]["mail_message_id"]

    def _original(self, mail: dict) -> bytes:
        if not mail.get("raw_path"):
            return b""
        try:
            return self._rest.storage_download(_RAW_BUCKET, mail["raw_path"])
        except SupabaseError as error:
            # 원문 파일이 저장소에서 사라진 접수 건도 조회는 되어야 한다. 아니면 수신이 "이미 있는 메일"을 확인하다 매번 멈춘다(2026-10-29 운영).
            # 원문이 필요한 쪽은 빈 값을 받아 스스로 실패한다.
            if error.code == "404":
                return b""
            raise

    def _request(self, row: dict) -> IntakeRequest:
        mail, order = row["mail_messages"], row.get("orders")
        order = order[0] if isinstance(order, list) and order else order  # 요청 한 건에 주문은 한 건
        raw = self._original(mail)
        return IntakeRequest(
            request_id=row["id"], message_id=mail["message_id"], sender_address=mail["from_address"],
            subject=mail.get("subject") or "", accepted_at=datetime.fromisoformat(row["created_at"]),
            status=RequestStatus(row["status"]), ai_stage=AiStage(row["ai_stage"]), raw_eml=raw,
            order_number=order["order_no"] if order else None, mail_date=_moment(mail.get("received_at")),
            in_reply_to=mail.get("in_reply_to"), body_text=mail.get("body_text") or "", source=mail["source"],
            owner_id=row.get("owner_id"))

    def _transition_error(self, before: IntakeRequest, error: SupabaseError) -> Exception:
        where = f"요청 {before.request_id}"
        if error.reason == "concurrent_change":
            return ConcurrentChangeError(f"{where}가 읽은 뒤에 다른 곳에서 바뀌었습니다. 다시 열어 확인해 주세요.")
        if error.reason in ("invalid_transition", "reason_required", "order_required"):
            if error.reason == "invalid_transition" and self.get(before.request_id).status is not before.status:
                return ConcurrentChangeError(f"{where}가 읽은 뒤에 다른 곳에서 바뀌었습니다. 다시 열어 확인해 주세요.")
            return TransitionError(f"{where}의 상태를 바꾸지 못했습니다. 원인: {error.message}. 해결: 현재 상태와 필요한 입력(반려 사유, 주문 번호)을 확인해 주세요.")
        return error  # forbidden 등은 역할·키 설정 문제라 그대로 올려 보낸다


def _iso(moment: datetime | None) -> str | None:
    if moment is None:
        return None
    if moment.tzinfo is None:
        raise ValueError("시각에 시간대가 없습니다. DB 세션 시간대로 해석되어 밀리므로 시간대를 붙여 넘겨 주세요(예: tz=UTC).")
    return moment.isoformat()


def _moment(value: str | None) -> datetime | None:
    return None if value is None else datetime.fromisoformat(value)


def _entry(request_id: str, row: dict) -> HistoryEntry:
    previous = row["from_status"]
    return HistoryEntry(request_id, None if previous is None else RequestStatus(previous), RequestStatus(row["to_status"]),
                        row["actor_id"] or "system", Role(row["actor_role"]), datetime.fromisoformat(row["created_at"]),
                        row.get("reason") or "")
