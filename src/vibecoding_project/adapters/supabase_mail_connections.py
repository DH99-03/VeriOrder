from dataclasses import dataclass
from datetime import datetime

from vibecoding_project.adapters.supabase_rw import SupabaseRw


@dataclass(frozen=True)
class MailConnection:
    connection_id: str
    profile_id: str  # 접수 건의 담당자(owner_id)가 된다
    account_email: str
    refresh_token: str


class SupabaseMailConnections:
    """사용자별 Gmail 연결 저장소. 열쇠는 DB 안 Vault에 암호화되어 있고 서버 키로 DB 함수를 거쳐서만 읽힌다(마이그레이션 15)."""

    def __init__(self, rest: SupabaseRw) -> None:
        self._rest = rest

    def save(self, profile_id: str, account_email: str, refresh_token: str) -> str:
        """연결을 만들거나, 같은 Gmail을 다시 연결했으면 열쇠만 바꾼다. 연결 id를 돌려준다."""
        return str(self._rest.rpc("save_mail_connection", {
            "p_profile_id": profile_id, "p_account_email": account_email, "p_refresh_token": refresh_token}))

    def connected_owner(self, account_email: str) -> str | None:
        """그 Gmail 주소를 지금 읽고 있는(connected) 회원의 id. 없으면 None. 만료·해제된 연결은 세지 않는다.
        같은 Gmail을 두 회원이 연결하면 먼저 읽는 쪽이 메일을 가져가 다른 회원의 접수함에 안 보이므로, 저장 전에 이것으로 막는다."""
        rows = self._rest.select("mail_connections", select="profile_id", account_email=f"eq.{account_email.strip().lower()}",
                                 status="eq.connected", limit="1")
        return str(rows[0]["profile_id"]) if rows else None

    def pollable(self) -> list[MailConnection]:
        rows = self._rest.rpc("list_pollable_mail_connections", {})
        return [MailConnection(row["connection_id"], row["profile_id"], row["account_email"], row["refresh_token"])
                for row in (rows if isinstance(rows, list) else [])]

    def for_profile(self, profile_id: str) -> MailConnection | None:
        """그 사용자가 연결해 둔 Gmail(받기·보내기에 같은 열쇠를 쓴다). 만료된 연결은 목록에 없어 None이다."""
        return next((c for c in self.pollable() if c.profile_id == profile_id), None)

    def mark(self, connection_id: str, *, status: str, checked_at: datetime) -> None:
        """status는 connected(읽음), expired(구글이 열쇠를 거부함). expired는 다음 수신에서 건너뛴다."""
        self._rest.rpc("mark_mail_connection", {
            "p_connection_id": connection_id, "p_status": status, "p_checked_at": checked_at.isoformat()})
