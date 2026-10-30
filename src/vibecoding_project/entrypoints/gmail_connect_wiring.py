from datetime import datetime, timezone

from vibecoding_project.adapters.gmail_oauth import OAuthClient
from vibecoding_project.adapters.gmail_source import GmailError
from vibecoding_project.adapters.supabase_mail_connections import SupabaseMailConnections
from vibecoding_project.adapters.supabase_rw import SupabaseRw
from vibecoding_project.entrypoints.composition import _DB_NAMES, _login_check, _required
from vibecoding_project.entrypoints.gmail_connect import GmailConnectDependencies
from vibecoding_project.entrypoints.http import HttpError, Setting


def gmail_connect_dependencies(setting: Setting) -> GmailConnectDependencies:
    """환경변수에서 연결 시작·완료 함수가 쓸 묶음을 만든다. 서명 비밀은 CRON_SECRET을 쓴다(용도 이름표를 붙여 서명한다)."""
    values = _required(setting, (*_DB_NAMES, "CRON_SECRET"))
    try:
        client = OAuthClient.from_setting(setting)
    except GmailError as error:
        raise HttpError(500, f"{error} 해결: 배포 환경변수에 넣어 주세요.") from error
    rest = SupabaseRw(values["NEXT_PUBLIC_SUPABASE_URL"], values["SUPABASE_SERVICE_ROLE_KEY"])
    connections = SupabaseMailConnections(rest)
    return GmailConnectDependencies(
        authenticate=_login_check(values, rest), client=client, state_secret=values["CRON_SECRET"],
        now=lambda: datetime.now(timezone.utc), save=connections.save, taken_by=connections.connected_owner)
