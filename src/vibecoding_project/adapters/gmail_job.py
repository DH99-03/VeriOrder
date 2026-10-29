from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from vibecoding_project.adapters.eml_parser import MailParseError, parse_eml
from vibecoding_project.adapters.gmail_source import GmailAuthError, GmailCredentials, GmailError, GmailSource
from vibecoding_project.adapters.supabase_request_repository import SupabaseRequestRepository
from vibecoding_project.adapters.supabase_rest import SupabaseError
from vibecoding_project.adapters.supabase_rw import SupabaseRw
from vibecoding_project.domain.intake import receive_mail
from vibecoding_project.domain.mail import ParsedMail
from vibecoding_project.domain.mail_triage import MailRejected
from vibecoding_project.domain.request import AiStage, IntakeRequest
from vibecoding_project.domain.request_repository import RequestRepository
from vibecoding_project.domain.workflow import WorkflowResult

Setting = Callable[[str], str | None]
MAX_PROBLEMS = 5  # 응답이 길어지지 않게, 읽지 못한 메일의 이유는 앞의 몇 개만 남긴다
MAX_EXTRACT = 5  # 한 번의 수신(5분마다)에서 AI로 추출하는 메일 수. 모델 호출이 느려 함수 제한 시간을 넘지 않게 하고, 남은 메일은 다음 수신에서 이어서 한다

# 접수한 메일을 업로드와 같은 흐름(추출·매칭·검증·판정·질문 초안)으로 처리한다: (원문, 시각, 담당자 id) → 처리 결과
Process = Callable[[bytes, datetime, str], WorkflowResult]


@dataclass(frozen=True)
class PollResult:
    """읽음(새 접수 건 있음) / 내용 없음(새 메일 없음) / 못 읽음(Gmail을 읽지 못함)을 받은 시각과 함께 돌려준다(FR-034)."""
    status: str
    checked_at: datetime
    received: int = 0
    duplicates: int = 0
    failed: int = 0
    message: str = ""
    problems: tuple[str, ...] = field(default=())
    expired: bool = False  # 구글이 열쇠를 거부했다(연결을 다시 해야 함). 응답에는 싣지 않고 연결 상태 표시에만 쓴다
    skipped: int = 0  # 광고·링크·개인정보로 제외한 메일 수. 저장하지 않았고 다음 호출에서 다시 읽어 다시 제외한다

    def as_dict(self) -> dict[str, Any]:
        return {"status": self.status, "checked_at": self.checked_at.isoformat(), "received": self.received,
                "duplicates": self.duplicates, "failed": self.failed, "skipped": self.skipped, "message": self.message,
                "problems": list(self.problems)}


class GmailTaggedRepository:
    """접수할 때 출처를 'gmail'로 바꿔 저장한다. 접수 흐름(receive_mail)이 출처를 모르므로 저장소 앞에서 붙인다."""

    def __init__(self, inner: RequestRepository) -> None:
        self._inner = inner

    def add(self, request: IntakeRequest, *, at: datetime) -> None:
        self._inner.add(replace(request, source="gmail"), at=at)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


def poll_inbox(source: GmailSource, repo: RequestRepository, *, now: datetime, new_id: Callable[[], str] = lambda: str(uuid4()),
               parse: Callable[[bytes], ParsedMail] = parse_eml, limit: int = 25, owner_id: str, query: str | None = None,
               trusted_senders: frozenset[str] = frozenset(), process: Process | None = None, max_extract: int = MAX_EXTRACT) -> PollResult:
    """받은편지함의 최근 메일 중 아직 접수하지 않은 것을 접수한다. 새 메일 감지 기준을 따로 저장하지 않는다.

    같은 Message-ID는 다시 접수하지 않으므로(receive_mail) 중간에 끊겼다가 다시 불러도 같은 결과로 수렴한다.
    메일 한 통을 읽지 못해도 나머지는 계속한다. Gmail 자체를 읽지 못하면 아무것도 접수하지 않고 '못 읽음'이다.

    process를 주면 접수한 메일을 업로드와 같은 흐름으로 끝까지 처리한다(AI 추출 포함). 추출이 실패한 메일은 접수만 된 채 남고
    다음 수신에서 이어서 처리한다(handle_incoming_mail이 '접수만 된' 요청을 이어서 처리한다). process가 없으면 접수만 한다.
    """
    try:
        refs = source.recent_refs(limit) if query is None else source.recent_refs(limit, query)
    except GmailAuthError as error:
        return PollResult("failed", now, message=str(error), expired=True)
    except GmailError as error:
        return PollResult("failed", now, message=str(error))
    tagged = GmailTaggedRepository(repo)
    received = duplicates = failed = skipped = 0
    skip_reasons: set[str] = set()
    problems: list[str] = []
    extracted = deferred = 0
    attempted: set[str] = set()  # 이번 수신에서 이미 추출을 시도한 메일(실패해도 같은 수신에서 또 부르지 않는다)
    for ref in refs:
        try:
            existing = repo.find_by_message_id(ref.message_id)
            if existing is not None and (process is None or existing.ai_stage is not AiStage.CLASSIFIED):
                duplicates += 1
                continue
            if process is not None and extracted >= max_extract:  # 한도를 넘으면 접수도 미루고 다음 수신에서 한다(메일은 2일 동안 다시 읽힌다)
                deferred += 1
                continue
            raw = source.fetch_raw(ref.gmail_id) if existing is None else existing.raw_eml
            if process is None:
                result = receive_mail(raw, tagged, now=now, new_id=new_id, parse=parse,  # type: ignore[arg-type]
                                     owner_id=owner_id, trusted_senders=trusted_senders)
            else:
                extracted += 1
                attempted.add(ref.message_id)
                result = process(raw, now, owner_id)
        except MailRejected as rejected:
            skipped += 1
            skip_reasons.update(rejected.reasons)
            continue
        except (GmailError, MailParseError) as error:
            failed += 1
            if len(problems) < MAX_PROBLEMS:
                problems.append(str(error))
            continue
        except SupabaseError as error:  # 메일 한 통의 DB 거부가 나머지 메일 수신을 멈추지 않게 한다. 코드와 사유만 남긴다
            failed += 1
            if len(problems) < MAX_PROBLEMS:
                problems.append(f"DB가 요청을 거부했습니다(상태 {error.http_status}, 코드 {error.code}, 사유 {error.reason}).")
            continue
        except Exception as error:  # 추출(모델 호출 등)에서 난 예기치 못한 오류도 그 메일만 미룬다. 원인 문구에는 비밀이 섞일 수 있어 종류만 남긴다
            if process is None:
                raise
            failed += 1
            if len(problems) < MAX_PROBLEMS:
                problems.append(f"메일 추출 중 오류가 났습니다({type(error).__name__}). 접수는 되었고 다음 수신에서 다시 시도합니다.")
            continue
        received, duplicates = received + (not result.duplicate), duplicates + result.duplicate
    retried = 0
    if process is not None and extracted < max_extract:
        # 위 목록에서 처리되지 못한 채 남은 건(라벨이 떼였거나 검색 기간 2일을 넘긴 메일, 목록 밖이 된 메일)을 DB에서 직접 찾아 이어서 처리한다.
        # 목록을 거치지 않으므로 원인이 목록 쪽에 있어도 풀린다. 처리 중 오류는 위와 같이 그 건만 미루고 종류만 남긴다.
        budget = max_extract - extracted
        for waiting in repo.unprocessed(owner_id, max_extract + len(attempted)):
            if retried >= budget:
                break
            if waiting.message_id in attempted:
                continue
            if not waiting.raw_eml:
                failed += 1
                if len(problems) < MAX_PROBLEMS:
                    problems.append("접수된 메일의 원문 파일이 없어 다시 처리하지 못했습니다.")
                continue
            retried += 1
            try:
                process(waiting.raw_eml, now, owner_id)
            except MailRejected as rejected:
                skipped += 1
                skip_reasons.update(rejected.reasons)
            except Exception as error:  # 한 건의 오류가 나머지를 막지 않는다. 원인 문구에는 비밀이 섞일 수 있어 종류만 남긴다
                failed += 1
                if len(problems) < MAX_PROBLEMS:
                    problems.append(f"접수된 메일 추출 중 오류가 났습니다({type(error).__name__}). 다음 수신에서 다시 시도합니다.")
    note = f" 제외 {skipped}통({', '.join(sorted(skip_reasons))})." if skipped else ""
    note += f" 추출 대기 {deferred}통은 다음 수신에서 처리합니다." if deferred else ""
    note += f" 접수만 되어 있던 {retried}통을 이어서 처리했습니다." if retried else ""
    if received:
        return PollResult("read", now, received, duplicates, failed, f"새 메일 {received}통을 접수했습니다.{note}", tuple(problems), skipped=skipped)
    return PollResult("empty", now, 0, duplicates, failed, f"새 메일이 없습니다.{note}", tuple(problems), skipped=skipped)


def run_poll(setting: Setting, *, source: GmailSource | None = None, repo: RequestRepository | None = None,
             now: datetime | None = None) -> PollResult:
    """Vercel 함수와 로컬이 같이 쓰는 한 번의 수신. 설정이 없으면 RuntimeError(원인에 값이 들어가지 않는다)."""
    if repo is None:
        url, secret = setting("NEXT_PUBLIC_SUPABASE_URL"), setting("SUPABASE_SERVICE_ROLE_KEY")
        if not url or not secret:
            raise RuntimeError("Supabase 주소와 서버 키 설정이 없습니다.")
        repo = SupabaseRequestRepository(SupabaseRw(url, secret))
    try:
        source = source or GmailSource(GmailCredentials.from_setting(setting))
    except GmailError as error:
        return PollResult("failed", now or datetime.now(timezone.utc), message=str(error))
    owner_id = setting("GMAIL_OWNER_PROFILE_ID")
    if not owner_id:  # 접수 건은 담당자의 것이라 누구 접수함에 넣을지 알아야 한다(Gmail을 연결한 사람의 profiles.id)
        return PollResult("failed", now or datetime.now(timezone.utc),
                          message="수신 담당자 설정이 없습니다. 환경변수 GMAIL_OWNER_PROFILE_ID에 Gmail을 연결한 담당자의 회원 id를 넣어 주세요.")
    return poll_inbox(source, repo, now=now or datetime.now(timezone.utc), owner_id=owner_id)
