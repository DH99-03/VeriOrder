"""챗봇의 순수 규칙: 입력 점검, 거래처·품목 확정, 시킴 판별, 답 문형. 모델과 DB 없이 시험한다.

답의 금액·수량·날짜는 저장된 값(AgreementFact)에서만 만든다. 모델이 쓴 문장은 어디에도 들어가지 않는다."""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal

from vibecoding_project.domain.catalog import Catalog, Customer, Product
from vibecoding_project.domain.chat import (
    AgreementFact, AgreementKind, ChatAnswer, ChatInputError, ChatIntent, ChatTurn, Classification, DraftResult, DraftTopic,
    Source)
from vibecoding_project.domain.matching import CustomerMatch, match_product, normalize_key

MAX_QUESTION_CHARS = 500  # 가정: 한 질문의 상한. 평가로 조정한다(spec Q-25와 같은 방식)
MAX_HISTORY_TURNS = 6  # 가정: 함께 보내는 최근 대화 쌍의 수(spec Q-18)

REFUSAL_TEXT = "챗봇은 조회와 초안 작성만 합니다. 주문 등록·메일 발송·수정·합의 저장은 주문 화면에서 직접 확인하고 승인해 주세요."
NOT_FOUND_TEXT = "확인할 수 없음: 승인한 주문과 저장한 합의에서 찾지 못했습니다. 근거 없이 값을 만들지 않습니다."
OUT_OF_SCOPE_TEXT = "업무와 관련 없는 질문에는 답할 수 없습니다. 승인한 주문이나 합의한 단가·수량·납기를 물어봐 주세요."
GENERIC_CLARIFY_TEXT = "어떤 합의를 확인할까요? 거래처와 품목, 단가·수량·납기 중 무엇인지 알려 주세요."
UNSUPPORTED_TEXT = {
    ChatIntent.STATUS: "협의 상태 질문은 아직 지원하지 않습니다.",
    ChatIntent.DRAFT_REQUEST: "질문 메일 초안 요청은 아직 지원하지 않습니다.",
}
SCREEN_HINT_TEXT = "챗봇은 승인한 주문과 저장한 합의의 단가·수량·납기만 조회합니다. 이 내용은 {screen}에서 확인해 주세요."
DRAFT_NEEDS_REQUEST_TEXT = "초안을 올릴 접수 건을 알 수 없습니다. 접수 건 화면에서 챗봇을 열어 다시 요청해 주세요."
DRAFT_REQUEST_NOT_FOUND_TEXT = "접수 건을 찾을 수 없습니다. 본인이 접수한 건에서만 초안을 만들 수 있습니다."
UNAVAILABLE_TEXT = "지금은 질문을 이해하지 못했습니다. 잠시 뒤 다시 시도해 주세요. 저장된 값은 바뀌지 않았습니다."

_ORDER_ENDING = (r"(?:해\s*줘|해\s*주세요|해\s*달라|해\s*줄래|해\s*주라|해라|하세요|해\s*놔|시켜|해\s*주시|해\s*줄\s*수"
                 r"|부탁\s*(?:해\s*요|해\s*줘|드려요|드립니다|드릴게요|합니다))")
_ACTION = re.compile(
    rf"(?:등록|발송|전송|저장|수정|삭제|승인|반려|취소)\s*(?:도|까지)?\s*(?:좀\s*)?{_ORDER_ENDING}|보내\s*(?:줘|주세요|달라|줄래|라)"
)


@dataclass(frozen=True)
class Resolution:
    """질문의 거래처·품목·종류를 회사 설정과 대조한 결과."""

    status: str  # "ready" | "clarify"(되묻기) | "not_found"
    customer: Customer | None = None
    product: Product | None = None
    kind: AgreementKind | None = None
    message: str = ""


def check_question(text: str) -> str:
    where = "챗봇 질문"
    question = text.strip()
    if not question:
        raise ChatInputError(f"{where}을 받지 못했습니다. 원인: 질문이 비어 있습니다. 해결: 확인할 내용을 적어 주세요.")
    if len(question) > MAX_QUESTION_CHARS:
        raise ChatInputError(
            f"{where}이 너무 깁니다. 원인: {MAX_QUESTION_CHARS}자를 넘습니다. 해결: 짧게 줄여 다시 보내 주세요.")
    if any(ord(char) < 32 and char not in "\n\t" for char in question):
        raise ChatInputError(f"{where}을 읽지 못했습니다. 원인: 읽을 수 없는 제어 문자가 있습니다. 해결: 글자만 남기고 다시 보내 주세요.")
    return question


def trim_history(history: Sequence[ChatTurn], max_turns: int = MAX_HISTORY_TURNS) -> tuple[ChatTurn, ...]:
    """최근 대화만 남긴다. user·assistant가 아닌 역할은 버린다(요청이 보낸 값이라 믿지 않는다)."""
    valid = [turn for turn in history if turn.role in ("user", "assistant")]
    return tuple(valid[-max_turns * 2:])


def has_action_request(text: str) -> bool:
    """분류가 놓쳐도 시킴을 거르는 보조 판별. 단어만 들어 있는 질문은 시킴으로 보지 않는다."""
    return bool(_ACTION.search(text))


def match_customer(text: str, customers: Sequence[Customer]) -> CustomerMatch:
    """이름·별칭·id·발신 주소가 정확히 같으면 찾고, 일부만 같으면 하나여도 고르지 않고 되묻는 후보로만 돌려준다.

    발신 주소로도 찾는 이유: Gmail로 들어온 거래처는 보낸 사람 주소로 등록되고, 담당자도 그 주소로 기억한다."""
    key = normalize_key(text)
    if not key:
        return CustomerMatch("none", None, ())
    exact = tuple(c for c in customers if key in {normalize_key(n) for n in (c.id, c.name, *c.aliases, *c.sender_addresses)})
    if exact:
        return CustomerMatch("matched", exact[0], exact) if len(exact) == 1 else CustomerMatch("ambiguous", None, exact)
    partial = tuple(c for c in customers if len(key) >= 2 and key in normalize_key(c.name))
    return CustomerMatch("ambiguous", None, partial) if partial else CustomerMatch("none", None, ())


def resolve_entities(
    classification: Classification, catalog: Catalog, learned_aliases: Mapping[str, str]
) -> Resolution:
    """모자라거나 애매하면 추측하지 않고 되묻고, 회사 설정에 없으면 not_found로 돌려준다."""
    kind = classification.kind
    if kind is None:
        return Resolution("clarify", message="단가·수량·납기 중 무엇을 확인할까요?")
    if not (classification.customer_text or "").strip():
        return Resolution("clarify", kind=kind, message="어느 거래처인지 알려 주세요.")
    customer_match = match_customer(classification.customer_text, catalog.customers)
    if customer_match.status == "none":
        return Resolution("not_found", kind=kind)
    if customer_match.status == "ambiguous":
        return Resolution("clarify", kind=kind, message=_candidates("거래처", customer_match.candidates))
    needs_product = kind in (AgreementKind.UNIT_PRICE, AgreementKind.QUANTITY)
    product_text = (classification.product_text or "").strip()
    if not product_text:
        if needs_product:
            return Resolution("clarify", customer_match.customer, None, kind, "어느 품목인지 알려 주세요.")
        return Resolution("ready", customer_match.customer, None, kind)
    product_match = match_product(product_text, catalog.products, learned_aliases)
    if product_match.status == "none":
        return Resolution("not_found", customer_match.customer, None, kind)
    if product_match.status == "ambiguous":
        return Resolution("clarify", customer_match.customer, None, kind, _candidates("품목", product_match.candidates))
    return Resolution("ready", customer_match.customer, product_match.product, kind)


def format_value(fact: AgreementFact) -> str:
    """저장된 값만으로 글을 만든다."""
    if fact.kind in (AgreementKind.UNIT_PRICE, AgreementKind.QUANTITY) and fact.value_number is not None:
        number = _number(fact.value_number)
        if fact.kind is AgreementKind.QUANTITY:
            return f"{number}{fact.unit or ''}"
        if fact.currency in (None, "KRW", "원"):
            return f"{number}원"
        return f"{number} {fact.currency}"
    if fact.kind is AgreementKind.DELIVERY_DATE and fact.value_date is not None:
        return fact.value_date.isoformat()
    return fact.summary


def answer_current(resolution: Resolution, fact: AgreementFact) -> ChatAnswer:
    return ChatAnswer(_head(resolution, f"현재 {_what(fact)}") + format_value(fact), ChatIntent.CURRENT_VALUE,
                      sources=(_mail_source(fact, _label(fact)),))


def answer_evidence(resolution: Resolution, current: AgreementFact, previous: Sequence[AgreementFact]) -> ChatAnswer:
    lines = [_head(resolution, f"현재 {_what(current)}") + format_value(current)]
    sources = [_mail_source(current, _label(current, "현재 "))]
    if previous:
        for old in previous:
            lines.append(f"이전 {_what(old)}(대체됨): {format_value(old)}")
            sources.append(_mail_source(old, _label(old, "이전 ")))
    else:
        lines.append("이전 합의가 없습니다.")
    return ChatAnswer("\n".join(lines), ChatIntent.EVIDENCE, sources=tuple(sources))


def answer_not_found(intent: ChatIntent) -> ChatAnswer:
    return ChatAnswer(NOT_FOUND_TEXT, intent)


def answer_clarify(message: str) -> ChatAnswer:
    return ChatAnswer(message, ChatIntent.UNCLEAR, clarification=message)


# 챗봇이 답하지 않는 정보(승인 대기, 접수, 주문 목록 등)를 묻는 말 → 그것을 볼 수 있는 화면(docs/IA.md). 위에서부터 먼저 맞는 것을 쓴다.
_SCREENS = (
    (("발송 대기", "보낼 메일", "나갈 메일", "메일 초안"), "보낼 메일함"),
    (("승인 대기", "승인대기", "접수함", "접수 건", "접수된", "새 메일", "업로드"), "접수함"),
    (("주문 목록", "주문번호", "등록된 주문", "주문 상세", "주문 내역"), "주문 화면"),
    (("시세", "환율", "편차", "권장 범위", "분석"), "분석 화면"),
    (("허용 오차", "회사 설정", "상품 단위", "별칭"), "회사 설정 화면"),
    (("gmail 연결", "메일함 연결", "메일 연결"), "설정의 메일 연결 화면"),
)


def screen_for(question: str) -> str | None:
    """질문이 챗봇 범위 밖의 화면 정보를 묻는 것이면 그 화면 이름을, 아니면 None."""
    text = question.casefold()
    return next((screen for words, screen in _SCREENS if any(word in text for word in words)), None)


def answer_out_of_scope(question: str = "") -> ChatAnswer:
    screen = screen_for(question)
    return ChatAnswer(OUT_OF_SCOPE_TEXT if screen is None else SCREEN_HINT_TEXT.format(screen=screen), ChatIntent.OUT_OF_SCOPE)


def answer_unsupported(intent: ChatIntent, question: str = "") -> ChatAnswer:
    # 모델이 화면 정보를 묻는 말("승인 대기 중인 메일 있어?")을 협의 상태(status)로 분류해도 협의 상태 안내가 아니라 화면을 알려 준다
    screen = screen_for(question) if intent is ChatIntent.STATUS else None
    return ChatAnswer(UNSUPPORTED_TEXT[intent] if screen is None else SCREEN_HINT_TEXT.format(screen=screen), intent)


def answer_unavailable() -> ChatAnswer:
    return ChatAnswer(UNAVAILABLE_TEXT, ChatIntent.UNCLEAR)


def answer_refusal(lookup: ChatAnswer | None = None) -> ChatAnswer:
    """시킴은 거부한다. 조회가 함께 있었으면 조회 답을 남기고 거부 안내를 덧붙인다."""
    if lookup is None:
        return ChatAnswer(REFUSAL_TEXT, ChatIntent.ACTION_REQUEST, refused=True)
    return replace(lookup, text=f"{lookup.text}\n{REFUSAL_TEXT}", refused=True)


def _head(resolution: Resolution, what: str) -> str:
    parts = [resolution.customer.name if resolution.customer else "", resolution.product.name if resolution.product else ""]
    kind = resolution.kind.label if resolution.kind else ""
    return " ".join(part for part in parts if part) + f" {what} {kind}: "


def _what(fact: AgreementFact) -> str:
    return "승인한 주문" if fact.origin == "order" else "합의"


def _label(fact: AgreementFact, prefix: str = "") -> str:
    # 합의는 예전 문구를 그대로 쓰고("합의 근거 메일"), 승인한 주문은 출처가 보이게 "승인한 주문의 근거 메일"로 한다
    return f"{prefix}{_what(fact)}의 근거 메일" if fact.origin == "order" else f"{prefix}합의 근거 메일"


def _mail_source(fact: AgreementFact, label: str) -> Source:
    return Source("mail", fact.source_mail_id, fact.request_id, label)


def _number(value: Decimal) -> str:
    text = format(value, ",f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _candidates(label: str, items: Sequence) -> str:
    names = ", ".join(item.name for item in items)
    return f"{label}가 하나로 정해지지 않았습니다. 후보: {names}. 어느 쪽인지 알려 주세요."


@dataclass(frozen=True)
class DraftResolution:
    """초안 요청의 거래처·품목을 회사 설정과 대조한 결과."""

    status: str  # "ready" | "clarify" | "not_found"
    topic: DraftTopic | None = None
    message: str = ""


def resolve_draft(
    classification: Classification, catalog: Catalog, learned_aliases: Mapping[str, str], question: str
) -> DraftResolution:
    """초안에는 거래처가 필요하고 품목·종류는 선택이다. 애매하면 추측하지 않고 되묻는다."""
    if not (classification.customer_text or "").strip():
        return DraftResolution("clarify", message="어느 거래처에 보낼 초안인지 알려 주세요.")
    customer_match = match_customer(classification.customer_text, catalog.customers)
    if customer_match.status == "none":
        return DraftResolution("not_found")
    if customer_match.status == "ambiguous":
        return DraftResolution("clarify", message=_candidates("거래처", customer_match.candidates))
    product_name = None
    if (classification.product_text or "").strip():
        product_match = match_product(classification.product_text, catalog.products, learned_aliases)
        if product_match.status == "none":
            return DraftResolution("not_found")
        if product_match.status == "ambiguous":
            return DraftResolution("clarify", message=_candidates("품목", product_match.candidates))
        product_name = product_match.product.name
    return DraftResolution("ready", DraftTopic(customer_match.customer.name, product_name, classification.kind, question))


def answer_draft(result: DraftResult) -> ChatAnswer:
    """초안은 저장하지 않고 답에 실어 보여 준다. 검토에서 끝내 고치지 못한 점은 초안이 아니라 이 답에 적는다(초안이 거래처에 나갈 수 있어서)."""
    text = f"질문 메일 초안을 만들었습니다(제목: {result.subject}). 아래에서 저장하면 보낼 메일함에 올라가고, 보낼지는 보낼 메일함에서 정합니다."
    if result.problems:
        text += "\n검토에서 확인이 필요한 점: " + "; ".join(result.problems)
    return ChatAnswer(text, ChatIntent.DRAFT_REQUEST, draft=result)


def answer_draft_needs_request() -> ChatAnswer:
    return answer_clarify(DRAFT_NEEDS_REQUEST_TEXT)


def answer_draft_request_not_found() -> ChatAnswer:
    return ChatAnswer(DRAFT_REQUEST_NOT_FOUND_TEXT, ChatIntent.DRAFT_REQUEST)

