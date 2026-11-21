from dataclasses import replace
from datetime import datetime, timezone
from uuid import uuid4

from vibecoding_project.adapters.attachment_reader import read_attachment
from vibecoding_project.adapters.eml_parser import parse_eml
from vibecoding_project.adapters.supabase_catalog import add_customer, load_catalog_from_db, load_settings_from_db
from vibecoding_project.adapters.supabase_order_repository import SupabaseOrderRepository, next_order_number
from vibecoding_project.adapters.supabase_outbound_repository import SupabaseOutboundRepository
from vibecoding_project.adapters.supabase_request_repository import SupabaseRequestRepository
from vibecoding_project.adapters.supabase_rw import SupabaseRw
from vibecoding_project.domain.order_extraction import OrderTextModel
from vibecoding_project.domain.sender_customer import register_new_sender
from vibecoding_project.domain.workflow import WorkflowContext, handle_incoming_mail
from vibecoding_project.entrypoints.agreement import AgreementDependencies
from vibecoding_project.entrypoints.auth import Caller, authenticate
from vibecoding_project.entrypoints.chat import ChatDependencies
from vibecoding_project.entrypoints.http import HttpError, Setting
from vibecoding_project.entrypoints.decide import DecideDependencies
from vibecoding_project.entrypoints.outbound import OutboundDependencies
from vibecoding_project.entrypoints.register import RegisterDependencies
from vibecoding_project.entrypoints.upload import UploadDependencies, direct_handle

_DB_NAMES = ("NEXT_PUBLIC_SUPABASE_URL", "NEXT_PUBLIC_SUPABASE_ANON_KEY", "SUPABASE_SERVICE_ROLE_KEY")
_NAMES = (*_DB_NAMES, "LLM_API_KEY", "LLM_MODEL")


class _NoModel:
    """승인·등록은 추출 모델을 쓰지 않는다. 실수로 부르면 곧바로 알리게 한다."""

    def extract(self, sources):
        raise RuntimeError("이 서버 함수는 추출 모델을 쓰지 않습니다")


def _required(setting: Setting, names: tuple[str, ...]) -> dict[str, str]:
    values = {name: setting(name) for name in names}
    missing = [name for name, value in values.items() if not value]
    if missing:  # 이름만 알린다(값은 비밀)
        raise HttpError(500, f"서버 설정이 빠졌습니다. 원인: 환경변수 {', '.join(missing)}이(가) 없습니다. 해결: 배포 환경변수에 넣어 주세요.")
    return values


def _llm(setting: Setting, values: dict[str, str]) -> tuple[str, str, str]:
    """(AI 회사, 키, 모델 이름). 회사는 LLM_PROVIDER로 고른다(비우면 anthropic)."""
    from vibecoding_project.adapters.llm_provider import UnknownProviderError, provider_name

    try:
        return provider_name(setting("LLM_PROVIDER")), values["LLM_API_KEY"], values["LLM_MODEL"]
    except UnknownProviderError as error:
        raise HttpError(500, f"서버 설정이 잘못됐습니다. 원인: {error}") from error


def _login_check(values: dict[str, str], rest: SupabaseRw):
    return lambda header: authenticate(header, url=values["NEXT_PUBLIC_SUPABASE_URL"],
                                       anon_key=values["NEXT_PUBLIC_SUPABASE_ANON_KEY"], rest=rest)


def _request_sender(rw: SupabaseRw, request_id: str) -> str | None:
    """접수 건의 원본 메일 보낸 주소. rw가 사용자 토큰이면 본인 접수 건만 보인다(없으면 None)."""
    rows = rw.select("requests", select="id,mail_messages(from_address)", id=f"eq.{request_id}")
    return rows[0]["mail_messages"]["from_address"] if rows and rows[0].get("mail_messages") else None


def _latest_request_from(rw: SupabaseRw, addresses: tuple[str, ...]) -> str | None:
    """그 주소들에서 온 가장 최근 접수 건 id. rw가 사용자 토큰이면 본인 접수 건만 보인다."""
    quoted = ",".join('"' + address.replace('"', "") + '"' for address in addresses)
    rows = rw.select("requests", **{"select": "id,created_at,mail_messages!inner(from_address)",
                                    "mail_messages.from_address": f"in.({quoted})", "order": "created_at.desc", "limit": "1"})
    return rows[0]["id"] if rows else None


def build_workflow_context(rest: SupabaseRw, model: OrderTextModel, model_name: str) -> WorkflowContext:
    """저장소·카탈로그·회사 설정을 DB에서 읽어 업무 흐름이 쓸 묶음을 만든다. 요청마다 새로 읽는다(설정 변경이 바로 반영)."""
    return WorkflowContext(
        requests=SupabaseRequestRepository(rest), orders=SupabaseOrderRepository(rest), outbound=SupabaseOutboundRepository(rest),
        catalog=load_catalog_from_db(rest), settings=load_settings_from_db(rest), parse=parse_eml,
        read_attachment=read_attachment, model=model, model_name=model_name,
        new_request_id=lambda: str(uuid4()), new_outbound_id=lambda: str(uuid4()))


def upload_dependencies(setting: Setting) -> UploadDependencies:
    values = _required(setting, _NAMES)
    rest = SupabaseRw(values["NEXT_PUBLIC_SUPABASE_URL"], values["SUPABASE_SERVICE_ROLE_KEY"])
    llm = _llm(setting, values)

    def context() -> WorkflowContext:
        # 처음 쓸 때만 불러 로그인 확인 실패 같은 빠른 거절이 느려지지 않게 한다
        from vibecoding_project.adapters.llm_provider import build_order_model

        return build_workflow_context(rest, build_order_model(*llm), llm[2])

    handle = direct_handle
    if setting("MAIL_GRAPH") == "1":  # 기본은 기존 직선 흐름. 켜면 단계형 그래프(결과는 같고 단계 기록이 붙는다)
        def handle(ctx, raw, now, owner_id):
            from vibecoding_project.adapters.graphs.mail_graph import MailGraph

            graph_result = MailGraph(ctx).handle(raw, now=now, owner_id=owner_id)
            return graph_result.result, graph_result.steps

    return UploadDependencies(_login_check(values, rest), context, lambda: datetime.now(timezone.utc), handle)


def decide_dependencies(setting: Setting) -> DecideDependencies:
    values = _required(setting, _DB_NAMES)
    url, anon = values["NEXT_PUBLIC_SUPABASE_URL"], values["NEXT_PUBLIC_SUPABASE_ANON_KEY"]
    rest = SupabaseRw(url, values["SUPABASE_SERVICE_ROLE_KEY"])
    return DecideDependencies(
        authenticate=_login_check(values, rest), read=SupabaseRequestRepository(rest),
        as_caller=lambda caller: SupabaseRequestRepository(SupabaseRw(url, anon, user_jwt=caller.token)),
        now=lambda: datetime.now(timezone.utc))


def register_dependencies(setting: Setting) -> RegisterDependencies:
    values = _required(setting, _DB_NAMES)
    rest = SupabaseRw(values["NEXT_PUBLIC_SUPABASE_URL"], values["SUPABASE_SERVICE_ROLE_KEY"])
    return RegisterDependencies(
        authenticate=_login_check(values, rest), context=lambda: build_workflow_context(rest, _NoModel(), "none"),
        now=lambda: datetime.now(timezone.utc), new_order_id=lambda: str(uuid4()), new_order_number=next_order_number(rest))


def chat_dependencies(setting: Setting) -> ChatDependencies:
    values = _required(setting, (*_DB_NAMES, "LLM_API_KEY", "LLM_MODEL"))
    url, anon = values["NEXT_PUBLIC_SUPABASE_URL"], values["NEXT_PUBLIC_SUPABASE_ANON_KEY"]
    service = SupabaseRw(url, values["SUPABASE_SERVICE_ROLE_KEY"])  # 로그인 확인과 회사 설정(카탈로그) 읽기에만 쓴다. 사용자 데이터는 읽지 않는다
    llm = _llm(setting, values)

    def graph_for(caller: Caller):
        # 처음 쓸 때만 불러 로그인 확인 실패 같은 빠른 거절이 import 시간(약 4초)을 치르지 않게 한다
        from vibecoding_project.adapters.graphs.chat_graph import ChatGraph
        from vibecoding_project.adapters.llm_provider import build_classifier, build_draft_composer
        from vibecoding_project.adapters.supabase_agreement_reader import SupabaseAgreementReader
        from vibecoding_project.adapters.supabase_chat_draft_service import SupabaseChatDraftService
        from vibecoding_project.adapters.supabase_order_reader import SupabaseOrderReader
        from vibecoding_project.domain.chat_readers import NewestFirstReader

        as_user = SupabaseRw(url, anon, user_jwt=caller.token)  # 사용자 토큰으로 읽는다(본인 것만 보임)
        drafts = SupabaseChatDraftService(as_user, build_draft_composer(*llm))
        return ChatGraph(build_classifier(*llm), NewestFirstReader([SupabaseAgreementReader(as_user), SupabaseOrderReader(as_user)]),
                         load_catalog_from_db(service), drafts=drafts, sender_of=lambda request_id: _request_sender(as_user, request_id),
                         latest_request_of=lambda addresses: _latest_request_from(as_user, addresses))

    return ChatDependencies(_login_check(values, service), graph_for, test_data=setting("TEST_DATA_MODE") == "1")


def agreement_dependencies(setting: Setting) -> AgreementDependencies:
    values = _required(setting, _DB_NAMES)
    url, anon = values["NEXT_PUBLIC_SUPABASE_URL"], values["NEXT_PUBLIC_SUPABASE_ANON_KEY"]
    service = SupabaseRw(url, values["SUPABASE_SERVICE_ROLE_KEY"])  # 로그인 확인(역할 읽기)에만 쓴다
    return AgreementDependencies(
        authenticate=_login_check(values, service),
        as_caller=lambda caller: SupabaseRw(url, anon, user_jwt=caller.token))


def outbound_dependencies(setting: Setting) -> OutboundDependencies:
    values = _required(setting, _DB_NAMES)
    url, anon = values["NEXT_PUBLIC_SUPABASE_URL"], values["NEXT_PUBLIC_SUPABASE_ANON_KEY"]
    service = SupabaseRw(url, values["SUPABASE_SERVICE_ROLE_KEY"])  # 쓰기와 로그인 확인에만 쓴다. 쓰기 전에 아래 두 확인을 사용자 토큰으로 먼저 한다

    def sender_address_of(caller: Caller, request_id: str) -> str | None:
        return _request_sender(SupabaseRw(url, anon, user_jwt=caller.token), request_id)

    def owns_mail(caller: Caller, outbound_id: str) -> bool:
        return bool(SupabaseRw(url, anon, user_jwt=caller.token).select("outbound_mails", select="id", id=f"eq.{outbound_id}"))

    def sender_for(caller: Caller):
        """실제 발송 스위치(OUTBOUND_SEND_ENABLED=1)가 꺼져 있으면 None(상태만 바뀜). 켜져 있으면 그 사용자의 Gmail 연결로 보내는 부품을 만든다."""
        if setting("OUTBOUND_SEND_ENABLED") != "1":
            return None
        from vibecoding_project.adapters.gmail_sender import GmailSender
        from vibecoding_project.adapters.gmail_source import GmailCredentials, GmailError
        from vibecoding_project.adapters.supabase_mail_connections import SupabaseMailConnections

        client_id, client_secret = setting("GOOGLE_OAUTH_CLIENT_ID"), setting("GOOGLE_OAUTH_CLIENT_SECRET")
        if not client_id or not client_secret:
            raise GmailError("Gmail 연결 설정이 서버에 없습니다.")
        connection = SupabaseMailConnections(service).for_profile(caller.user_id)
        if connection is None:
            raise GmailError("연결된 Gmail이 없습니다.")
        return GmailSender(GmailCredentials(client_id, client_secret, connection.refresh_token), connection.account_email)

    return OutboundDependencies(_login_check(values, service), SupabaseOutboundRepository(service), sender_address_of, owns_mail,
                                lambda: datetime.now(timezone.utc), lambda: str(uuid4()), sender_for, SupabaseRequestRepository(service))


def gmail_process(setting: Setting):
    """Gmail 수신이 접수한 메일을 업로드와 같은 흐름(추출·매칭·검증·판정·질문 초안)으로 처리하는 단계. 모델 설정이 없으면 None(접수만 한다).

    회사 설정과 카탈로그는 처음 쓸 때 한 번만 읽고 한 번의 수신 안에서 재사용한다. 접수 출처는 gmail로 남긴다."""
    url, secret, key, model_name = (setting(n) for n in ("NEXT_PUBLIC_SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "LLM_API_KEY", "LLM_MODEL"))
    if not (url and secret and key and model_name):
        return None
    rest, cache = SupabaseRw(url, secret), {}
    provider = _llm(setting, {"LLM_API_KEY": key, "LLM_MODEL": model_name})[0]

    def process(raw: bytes, now: datetime, owner_id: str):
        if "ctx" not in cache:
            # 새 메일이 있을 때만 불러 메일이 없는 수신이 느려지지 않게 한다
            from vibecoding_project.adapters.gmail_job import GmailTaggedRepository
            from vibecoding_project.adapters.llm_provider import build_order_model

            ctx = build_workflow_context(rest, build_order_model(provider, key, model_name), model_name)
            cache["ctx"] = replace(ctx, requests=GmailTaggedRepository(ctx.requests))
        # +order로 들어온 처음 보는 보낸 사람은 거래처로 등록한다(업로드는 등록된 주소만 받는다)
        cache["ctx"] = register_new_sender(cache["ctx"], raw, lambda customer: add_customer(rest, customer), lambda: str(uuid4()))
        return handle_incoming_mail(cache["ctx"], raw, now=now, owner_id=owner_id)

    return process
