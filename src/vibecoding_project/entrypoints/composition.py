from datetime import datetime, timezone
from uuid import uuid4

from vibecoding_project.adapters.attachment_reader import read_attachment
from vibecoding_project.adapters.eml_parser import parse_eml
from vibecoding_project.adapters.supabase_catalog import load_catalog_from_db, load_settings_from_db
from vibecoding_project.adapters.supabase_order_repository import SupabaseOrderRepository
from vibecoding_project.adapters.supabase_outbound_repository import SupabaseOutboundRepository
from vibecoding_project.adapters.supabase_request_repository import SupabaseRequestRepository
from vibecoding_project.adapters.supabase_rw import SupabaseRw
from vibecoding_project.domain.order_extraction import OrderTextModel
from vibecoding_project.domain.workflow import WorkflowContext
from vibecoding_project.entrypoints.auth import authenticate
from vibecoding_project.entrypoints.http import HttpError, Setting
from vibecoding_project.entrypoints.upload import UploadDependencies

_NAMES = ("NEXT_PUBLIC_SUPABASE_URL", "NEXT_PUBLIC_SUPABASE_ANON_KEY", "SUPABASE_SERVICE_ROLE_KEY", "LLM_API_KEY", "LLM_MODEL")


def build_workflow_context(rest: SupabaseRw, model: OrderTextModel, model_name: str) -> WorkflowContext:
    """저장소·카탈로그·회사 설정을 DB에서 읽어 업무 흐름이 쓸 묶음을 만든다. 요청마다 새로 읽는다(설정 변경이 바로 반영)."""
    return WorkflowContext(
        requests=SupabaseRequestRepository(rest), orders=SupabaseOrderRepository(rest), outbound=SupabaseOutboundRepository(rest),
        catalog=load_catalog_from_db(rest), settings=load_settings_from_db(rest), parse=parse_eml,
        read_attachment=read_attachment, model=model, model_name=model_name,
        new_request_id=lambda: str(uuid4()), new_outbound_id=lambda: str(uuid4()))


def upload_dependencies(setting: Setting) -> UploadDependencies:
    values = {name: setting(name) for name in _NAMES}
    missing = [name for name, value in values.items() if not value]
    if missing:  # 이름만 알린다(값은 비밀)
        raise HttpError(500, f"서버 설정이 빠졌습니다. 원인: 환경변수 {', '.join(missing)}이(가) 없습니다. 해결: 배포 환경변수에 넣어 주세요.")
    rest = SupabaseRw(values["NEXT_PUBLIC_SUPABASE_URL"], values["SUPABASE_SERVICE_ROLE_KEY"])

    def context() -> WorkflowContext:
        import anthropic  # 처음 쓸 때만 불러 로그인 확인 실패 같은 빠른 거절이 느려지지 않게 한다

        from vibecoding_project.adapters.anthropic_order_model import AnthropicOrderModel

        model = AnthropicOrderModel(anthropic.Anthropic(api_key=values["LLM_API_KEY"]), values["LLM_MODEL"])
        return build_workflow_context(rest, model, values["LLM_MODEL"])

    return UploadDependencies(
        authenticate=lambda header: authenticate(header, url=values["NEXT_PUBLIC_SUPABASE_URL"],
                                                 anon_key=values["NEXT_PUBLIC_SUPABASE_ANON_KEY"], rest=rest),
        context=context, now=lambda: datetime.now(timezone.utc))
