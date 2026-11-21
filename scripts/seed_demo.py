"""시연용 가상 주문 메일(fixtures/demo/*.eml)을 한 회원의 접수함에 넣는다. 업로드와 같은 흐름(AI 추출·매칭·검증·판정)을 그대로 탄다.

실행: py scripts/seed_demo.py --owner <회원 id> --dry-run   # DB에 쓰지 않고 추출 결과만 본다(회사 설정과 카탈로그는 DB에서 읽는다)
      py scripts/seed_demo.py --owner <회원 id>             # 실제로 넣는다

키와 주소는 .env에서 읽고 출력하지 않는다. 메일은 모두 가상 자료다(CLAUDE.md 5장).
Message-ID는 DB 전체에서 하나뿐이어야 해서 회원 id 앞 8자를 붙인다. 같은 회원에게 다시 돌리면 이미 넣은 메일은 건너뛴다.
"""
import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from vibecoding_project.adapters.env_file import read_setting  # noqa: E402
from vibecoding_project.adapters.llm_provider import build_order_model, provider_name  # noqa: E402
from vibecoding_project.adapters.supabase_rw import SupabaseRw  # noqa: E402
from vibecoding_project.domain.workflow import WorkflowContext, handle_incoming_mail  # noqa: E402
from vibecoding_project.entrypoints.composition import build_workflow_context  # noqa: E402

NAMES = ("NEXT_PUBLIC_SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "LLM_API_KEY", "LLM_MODEL")


def _context(dry_run: bool) -> WorkflowContext:
    values = {name: read_setting(name, ROOT) for name in NAMES}
    missing = [name for name, value in values.items() if not value]
    if missing:
        raise SystemExit(f"설정이 없습니다. 환경변수 {', '.join(missing)}을(를) .env에 직접 넣어 주세요.")
    provider = provider_name(read_setting("LLM_PROVIDER", ROOT))
    rest = SupabaseRw(values["NEXT_PUBLIC_SUPABASE_URL"], values["SUPABASE_SERVICE_ROLE_KEY"])
    model = build_order_model(provider, values["LLM_API_KEY"], values["LLM_MODEL"])
    ctx = build_workflow_context(rest, model, values["LLM_MODEL"])
    if not dry_run:
        return ctx
    from dataclasses import replace

    from vibecoding_project.adapters.memory_order_repository import MemoryOrderRepository
    from vibecoding_project.adapters.memory_outbound_repository import MemoryOutboundRepository
    from vibecoding_project.adapters.memory_request_repository import MemoryRequestRepository

    return replace(ctx, requests=MemoryRequestRepository(), orders=MemoryOrderRepository(), outbound=MemoryOutboundRepository())


def _describe(result) -> str:
    request = result.request
    if result.duplicate:
        return f"이미 있음(건너뜀) 단계={request.ai_stage.value}"
    lines = result.normalized.lines if result.normalized else ()
    items = ", ".join(f"{line.product_name or '?'} {line.quantity or '?'}{line.unit or '(단위 없음)'}" for line in lines) or "(품목 없음)"
    problems = sum(1 for check in result.checks if not check.ok)
    verdict = result.judgement.verdict.value if result.judgement else "-"
    customer = result.customer.status if result.customer else "-"
    unclear = [*result.normalized.header_ambiguous_fields, *(f for line in lines for f in line.ambiguous_fields)] if result.normalized else []
    return (f"단계={request.ai_stage.value} 판정={verdict} 거래처={customer} 걸린 검증={problems} "
            f"애매한 값={','.join(unclear) or '없음'} 질문 초안={'있음' if result.draft else '없음'} | {items}")


def main() -> int:
    parser = argparse.ArgumentParser(description="시연용 가상 주문 메일을 한 회원의 접수함에 넣는다.")
    parser.add_argument("--owner", required=True, help="접수함 주인의 회원 id(profiles.id)")
    parser.add_argument("--dry-run", action="store_true", help="DB에 쓰지 않고 추출 결과만 본다")
    parser.add_argument("--folder", default=str(ROOT / "fixtures" / "demo"))
    args = parser.parse_args()
    owner = str(UUID(args.owner))
    files = sorted(Path(args.folder).glob("*.eml"))
    if not files:
        raise SystemExit(f"메일 파일이 없습니다: {args.folder}")
    ctx = _context(args.dry_run)
    print(f"{'시험 실행(DB에 쓰지 않음)' if args.dry_run else 'DB에 넣기'} · 메일 {len(files)}통 · 회원 {owner[:8]}")
    failed = 0
    for path in files:
        raw = path.read_bytes().replace(b"{TAG}", owner[:8].encode())
        try:
            result = handle_incoming_mail(ctx, raw, now=datetime.now(timezone.utc), owner_id=owner)
            print(f"{path.name}: {_describe(result)}")
        except Exception as error:  # 한 통의 실패가 나머지를 막지 않게 한다. 원인 문구에는 비밀이 섞일 수 있어 종류만 남긴다
            failed += 1
            print(f"{path.name}: 실패({type(error).__name__})")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
