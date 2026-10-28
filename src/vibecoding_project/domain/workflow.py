"""부품(접수, 첨부 읽기, 추출, 검증, 판정, 질문 초안, 승인 대기함, 등록)을 순서대로 잇는 흐름.

이 흐름은 요청 상태를 승인으로 바꾸거나 주문을 만들거나 메일을 보내지 않는다(모두 담당자 승인 뒤).
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime

from vibecoding_project.domain.amendment import Judgement, Verdict, judge_incoming
from vibecoding_project.domain.catalog import Catalog, CompanySettings, Product
from vibecoding_project.domain.intake import receive_mail
from vibecoding_project.domain.mail_triage import trusted_senders
from vibecoding_project.domain.mail import Attachment, ParsedMail
from vibecoding_project.domain.matching import CustomerMatch, identify_customer, match_product
from vibecoding_project.domain.normalize import NormalizedOrder
from vibecoding_project.domain.order_extraction import OrderTextModel
from vibecoding_project.domain.order_repository import OrderRepository
from vibecoding_project.domain.orders import OrderHeader, OrderItem
from vibecoding_project.domain.outbound import OutboundKind, OutboundMail, queue_draft
from vibecoding_project.domain.outbound_repository import OutboundRepository
from vibecoding_project.domain.pipeline import process_mail
from vibecoding_project.domain.question_draft import build_question_draft
from vibecoding_project.domain.registration import RegistrationOutcome, run_registration
from vibecoding_project.domain.request import AiStage, IntakeRequest, RequestStatus
from vibecoding_project.domain.request_flow import change_status
from vibecoding_project.domain.request_repository import AttachmentOutcome, RequestRepository
from vibecoding_project.domain.roles import Actor, Role
from vibecoding_project.domain.source_text import TextChunk
from vibecoding_project.domain.validation import FxRate, LineCheck, validate_lines

_SYSTEM = Actor("system", Role.SYSTEM)


@dataclass(frozen=True)
class WorkflowContext:
    """흐름이 쓰는 저장소·회사 설정·바깥 도구. 모두 밖에서 넣는다(시각과 번호도)."""

    requests: RequestRepository
    orders: OrderRepository
    outbound: OutboundRepository
    catalog: Catalog
    settings: CompanySettings
    parse: Callable[[bytes], ParsedMail]
    read_attachment: Callable[[Attachment], list[TextChunk]]
    model: OrderTextModel
    model_name: str
    new_request_id: Callable[[], str]
    new_outbound_id: Callable[[], str]
    learned_aliases: Mapping[str, str] = field(default_factory=dict)
    fx: FxRate | None = None


@dataclass(frozen=True)
class WorkflowResult:
    """확인 화면이 읽을 한 묶음. 이미 처리된 중복 접수면 request·duplicate·notice만 채워진다."""

    request: IntakeRequest
    duplicate: bool
    notice: str
    customer: CustomerMatch | None
    normalized: NormalizedOrder | None
    products: tuple[Product | None, ...]
    checks: tuple[LineCheck, ...]
    judgement: Judgement | None
    draft: OutboundMail | None
    attachments: tuple[AttachmentOutcome, ...]


def handle_incoming_mail(ctx: WorkflowContext, raw_eml: bytes, *, now: datetime, owner_id: str) -> WorkflowResult:
    """메일 한 통을 접수해 확인 화면에 보일 것까지 만든다.

    같은 Message-ID가 이미 처리되었으면 다시 처리하지 않는다. 접수만 되고 처리되지 않은 요청
    (분류됨에서 멈춤)은 이어서 처리한다. 판정이 신규일 때만 질문 초안을 대기함에 올린다."""
    intake = receive_mail(raw_eml, ctx.requests, now=now, new_id=ctx.new_request_id, parse=ctx.parse, owner_id=owner_id,
                          trusted_senders=trusted_senders(ctx.catalog.customers))
    request = intake.request
    if intake.duplicate and request.ai_stage is not AiStage.CLASSIFIED:
        return WorkflowResult(request, True, intake.notice, None, None, (), (), None, None, ())
    processed = process_mail(
        request.request_id, ctx.requests, parse=ctx.parse, read_attachment=ctx.read_attachment,
        model=ctx.model, model_name=ctx.model_name, now=now,
    )
    mail = ctx.parse(request.raw_eml)
    customer = identify_customer(request.sender_address, ctx.catalog.customers)
    products = _match_products(ctx, processed.normalized)
    checks = validate_lines(processed.normalized, products, ctx.settings, ctx.fx)
    judgement = judge_incoming(
        ctx.requests, ctx.orders, new_request=request, mail=mail, new_order=processed.normalized,
        products=ctx.catalog.products, learned_aliases=ctx.learned_aliases,
    )
    if customer.status != "matched" or not all(check.ok for check in checks):
        # 검증·거래처 식별에서 걸린 것도 '확인 필요'다. 모두 통과해야만 extracted로 남는다
        ctx.requests.update_ai_stage(request.request_id, AiStage.NEEDS_REVIEW)
    draft = None
    if judgement.verdict is Verdict.NEW:
        draft = _queue_question(ctx, request, mail, customer, processed.normalized, checks, products)
    return WorkflowResult(
        ctx.requests.get(request.request_id), intake.duplicate, intake.notice, customer, processed.normalized,
        products, checks, judgement, draft, processed.attachments,
    )


def process_approved(
    requests: RequestRepository,
    orders: OrderRepository,
    request_id: str,
    *,
    customer_id: str,
    header: OrderHeader,
    items: Sequence[OrderItem],
    idempotency_key: str,
    at: datetime,
    new_order_id: Callable[[], str],
    new_order_number: Callable[[], str],
) -> RegistrationOutcome:
    """승인된 요청을 '처리 중'으로 바꾸고 주문으로 등록해 주문 번호와 함께 '완료'로 만든다.

    승인되지 않은 요청은 거부한다. 같은 키로 다시 불러도 주문은 한 건이다. 등록할 항목·헤더는
    확인 화면에서 담당자가 확정한 값을 호출하는 쪽이 준다."""
    if requests.get(request_id).status is RequestStatus.APPROVED:
        change_status(requests, request_id, RequestStatus.PROCESSING, actor=_SYSTEM, at=at)
    return run_registration(
        requests, orders, request_id, customer_id=customer_id, header=header, items=items,
        idempotency_key=idempotency_key, at=at, new_order_id=new_order_id, new_order_number=new_order_number,
    )


def match_products(ctx: WorkflowContext, order: NormalizedOrder) -> tuple[Product | None, ...]:
    """품명을 상품으로 매칭한다(handle_incoming_mail이 쓰는 것과 같은 단계). 단계형 흐름(그래프)이 단계마다 부를 수 있게 공개한다."""
    return _match_products(ctx, order)


def queue_question_draft(
    ctx: WorkflowContext,
    request: IntakeRequest,
    mail: ParsedMail,
    customer: CustomerMatch,
    order: NormalizedOrder,
    checks: Sequence[LineCheck],
    products: Sequence[Product | None],
) -> OutboundMail | None:
    """질문 초안을 만들어 승인 대기함에 올린다(handle_incoming_mail이 쓰는 것과 같은 단계)."""
    return _queue_question(ctx, request, mail, customer, order, checks, products)


def _match_products(ctx: WorkflowContext, order: NormalizedOrder) -> tuple[Product | None, ...]:
    return tuple(
        match_product(line.product_name or "", ctx.catalog.products, ctx.learned_aliases).product
        for line in order.lines
    )


def _queue_question(
    ctx: WorkflowContext,
    request: IntakeRequest,
    mail: ParsedMail,
    customer: CustomerMatch,
    order: NormalizedOrder,
    checks: Sequence[LineCheck],
    products: Sequence[Product | None],
) -> OutboundMail | None:
    question = build_question_draft(
        sender_address=request.sender_address,
        original_subject=mail.subject,
        customer_name=customer.customer.name if customer.customer else None,
        order=order,
        checks=checks,
        products=products,
    )
    if question is None:
        return None
    return queue_draft(
        ctx.outbound, request_id=request.request_id, kind=OutboundKind.QUESTION, to_address=question.to_address,
        subject=question.subject, body=question.body, created_by="ai", new_id=ctx.new_outbound_id,
    )
