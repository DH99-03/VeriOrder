"""Gmail로 들어온 메일의 보낸 사람을 거래처로 등록한다.

거래처는 발신 주소로 식별한다(FR-006). 업로드 시험 메일은 회사 설정에 등록된 가상 주소에서 왔지만,
Gmail 수신은 받는 주소에 +order를 붙여 보낸 메일만 라벨로 골라 들이므로, 그 문을 지나온 처음 보는
보낸 사람은 새 거래처로 본다. 그러면 거래처 식별·합의 저장·챗봇이 업로드 때와 같은 코드로 동작한다."""
from collections.abc import Callable
from dataclasses import replace

from vibecoding_project.domain.catalog import Customer
from vibecoding_project.domain.mail_triage import trusted_senders
from vibecoding_project.domain.matching import normalize_key
from vibecoding_project.domain.workflow import WorkflowContext

DEFAULT_CURRENCY = "KRW"


def register_new_sender(
    ctx: WorkflowContext, raw_eml: bytes, add_customer: Callable[[Customer], None], new_id: Callable[[], str]
) -> WorkflowContext:
    """처음 보는 보낸 사람이면 거래처를 저장하고, 그 거래처를 더한 카탈로그로 바꾼 묶음을 돌려준다. 아니면 그대로 돌려준다.

    읽을 수 없는 메일은 건드리지 않는다(접수 단계가 원인과 해결 힌트를 담아 알린다). 대량·자동 발송 메일은 거래처로 만들지 않는다."""
    try:
        mail = ctx.parse(raw_eml)
    except Exception:  # 파싱 오류는 바로 뒤 접수 단계가 같은 원문으로 다시 만나 사용자에게 알린다
        return ctx
    address = mail.sender_address.strip()
    if not address or mail.is_bulk or normalize_key(address) in trusted_senders(ctx.catalog.customers):
        return ctx
    customer = Customer(id=new_id(), name=mail.sender_name or address, aliases=(), sender_addresses=(address,),
                        currency=DEFAULT_CURRENCY)
    add_customer(customer)
    return replace(ctx, catalog=replace(ctx.catalog, customers=(*ctx.catalog.customers, customer)))
