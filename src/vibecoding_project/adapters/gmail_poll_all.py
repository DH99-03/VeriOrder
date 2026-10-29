from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone

from vibecoding_project.adapters.gmail_job import PollResult, Process, Setting, poll_inbox
from vibecoding_project.adapters.gmail_source import GmailCredentials, GmailError, GmailSource
from vibecoding_project.adapters.supabase_catalog import load_trusted_senders_from_db
from vibecoding_project.adapters.supabase_mail_connections import SupabaseMailConnections
from vibecoding_project.adapters.supabase_request_repository import SupabaseRequestRepository
from vibecoding_project.adapters.supabase_rest import SupabaseError
from vibecoding_project.adapters.supabase_rw import SupabaseRw
from vibecoding_project.domain.request_repository import RequestRepository

# 개인 메일이 DB와 외부 모델로 흘러가지 않게, 모든 메일함에서 이 라벨을 직접 붙인 메일만 읽는다(CLAUDE.md 5장: 업무 자료는 가상 자료만).
# 환경변수 메일함도 예외가 아니다: 시연용이어도 실제 계정이라 라벨 없이 받은편지함 전체를 읽으면 개인 메일이 접수된다(2026-10-28 실제로 8통이 들어왔다)
LABELED_QUERY = "label:veriorder newer_than:2d"
MAX_PROBLEMS = 5

SourceFactory = Callable[[GmailCredentials], GmailSource]


@dataclass(frozen=True)
class Mailbox:
    """한 번의 수신이 읽을 메일함 하나. connection_id가 있으면 읽은 결과를 연결 상태에 남긴다."""

    owner_id: str
    credentials: GmailCredentials | None
    problem: str | None = None  # 읽기 전에 이미 알게 된 설정 문제(있으면 읽지 않고 못 읽음으로 센다)
    query: str | None = None
    connection_id: str | None = None


def run_poll_all(setting: Setting, *, repo: RequestRepository | None = None, connections: SupabaseMailConnections | None = None,
                 now: datetime | None = None, source_factory: SourceFactory = GmailSource,
                 trusted_senders: frozenset[str] | None = None, process: Process | None = None) -> PollResult:
    """연결된 사용자별 메일함과 환경변수 메일함(시연용)을 모두 한 번씩 읽는다. 설정이 없으면 RuntimeError(원인에 값이 들어가지 않는다).

    trusted_senders는 링크를 거를 때 믿는 보낸 사람(등록된 거래처 발신 주소)이다. 안 주고 DB를 쓰면 DB에서 읽는다.
    process를 주면 접수한 메일을 업로드와 같은 흐름(AI 추출 포함)으로 끝까지 처리한다. 없으면 접수만 한다."""
    now = now or datetime.now(timezone.utc)
    if repo is None or connections is None:
        url, secret = setting("NEXT_PUBLIC_SUPABASE_URL"), setting("SUPABASE_SERVICE_ROLE_KEY")
        if not url or not secret:
            raise RuntimeError("Supabase 주소와 서버 키 설정이 없습니다.")
        rest = SupabaseRw(url, secret)
        repo = SupabaseRequestRepository(rest) if repo is None else repo
        connections = SupabaseMailConnections(rest) if connections is None else connections
        trusted_senders = load_trusted_senders_from_db(rest) if trusted_senders is None else trusted_senders
    mailboxes = [*_connected(setting, connections), *_environment(setting)]
    if not mailboxes:
        return PollResult("empty", now, message="연결된 메일함이 없습니다.")
    results = [_poll_one(box, repo, connections, source_factory, now, trusted_senders or frozenset(), process) for box in mailboxes]
    return _summarize(results, now)


def _connected(setting: Setting, connections: SupabaseMailConnections) -> list[Mailbox]:
    rows = connections.pollable()
    if not rows:
        return []
    client_id, client_secret = setting("GOOGLE_OAUTH_CLIENT_ID"), setting("GOOGLE_OAUTH_CLIENT_SECRET")
    if not client_id or not client_secret:
        problem = "Gmail 연결 설정이 빠졌습니다. 환경변수 GOOGLE_OAUTH_CLIENT_ID, GOOGLE_OAUTH_CLIENT_SECRET을 확인해 주세요."
        return [Mailbox(row.profile_id, None, problem, connection_id=row.connection_id) for row in rows]
    return [Mailbox(row.profile_id, GmailCredentials(client_id, client_secret, row.refresh_token), query=LABELED_QUERY,
                    connection_id=row.connection_id) for row in rows]


def _environment(setting: Setting) -> list[Mailbox]:
    if not setting("GMAIL_REFRESH_TOKEN"):  # 환경변수 메일함은 쓰지 않는 설정이다
        return []
    owner_id = setting("GMAIL_OWNER_PROFILE_ID")
    if not owner_id:
        return [Mailbox("", None, "수신 담당자 설정이 없습니다. 환경변수 GMAIL_OWNER_PROFILE_ID에 담당자의 회원 id를 넣어 주세요.")]
    try:
        return [Mailbox(owner_id, GmailCredentials.from_setting(setting), query=LABELED_QUERY)]
    except GmailError as error:
        return [Mailbox(owner_id, None, str(error))]


def _poll_one(box: Mailbox, repo: RequestRepository, connections: SupabaseMailConnections,
              source_factory: SourceFactory, now: datetime, trusted_senders: frozenset[str], process: Process | None = None) -> PollResult:
    if box.credentials is None:
        return PollResult("failed", now, message=box.problem or "메일함 설정이 없습니다.")
    try:
        result = poll_inbox(source_factory(box.credentials), repo, now=now, owner_id=box.owner_id, query=box.query,
                            trusted_senders=trusted_senders, process=process)
    except SupabaseError as error:  # 메일함 하나의 DB 거부가 다른 메일함의 수신까지 멈추지 않게 한다. 코드와 사유만 남긴다
        return PollResult("failed", now, message=f"DB가 요청을 거부했습니다(상태 {error.http_status}, 코드 {error.code}, 사유 {error.reason}).")
    except Exception as error:  # 예기치 못한 오류도 그 메일함만 못 읽음으로 센다. 원인 문구에는 비밀이 섞일 수 있어 종류만 남긴다
        return PollResult("failed", now, message=f"예기치 못한 오류가 났습니다({type(error).__name__}).")
    if box.connection_id:
        connections.mark(box.connection_id, status="expired" if result.expired else "connected", checked_at=now)
    return result


def _summarize(results: list[PollResult], now: datetime) -> PollResult:
    received = sum(r.received for r in results)
    duplicates = sum(r.duplicates for r in results)
    failed = sum(r.failed for r in results)
    skipped = sum(r.skipped for r in results)
    unread = [r for r in results if r.status == "failed"]
    problems = tuple(f"메일함 {i}: {text}" for i, r in enumerate(results, 1)
                     for text in ([r.message] if r.status == "failed" else list(r.problems)))[:MAX_PROBLEMS]
    if len(unread) == len(results):
        return PollResult("failed", now, 0, duplicates, failed, f"메일함 {len(results)}개를 모두 읽지 못했습니다.", problems)
    note = (f" 읽지 못한 메일함 {len(unread)}개가 있습니다." if unread else "") + (f" 제외한 메일 {skipped}통." if skipped else "")
    if received:
        return PollResult("read", now, received, duplicates, failed, f"메일함 {len(results)}개에서 새 메일 {received}통을 접수했습니다.{note}",
                          problems, skipped=skipped)
    return PollResult("empty", now, 0, duplicates, failed, f"메일함 {len(results)}개를 확인했고 새 메일이 없습니다.{note}", problems,
                      skipped=skipped)
