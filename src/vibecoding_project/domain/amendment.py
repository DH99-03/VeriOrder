"""새 메일이 신규인지, 열린 주문의 수정인지, 이미 온 내용의 중복인지 판정한다(FR-016·017, Q-5).

이어 붙이는 기준은 회신 헤더가 먼저, 다음이 같은 발신자의 같은 발주번호다. 품목 유사도는 증거로만 보이고
자동으로 이어 붙이는 데는 쓰지 않는다. 이 모듈은 판정만 하고 새 버전을 만들지는 않는다(승인은 담당자).
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum

from vibecoding_project.domain.catalog import Product
from vibecoding_project.domain.comparable import (
    Change,
    ComparableOrder,
    diff_orders,
    from_normalized,
    from_order_version,
)
from vibecoding_project.domain.extraction_json import ExtractionFormatError, order_from_dict
from vibecoding_project.domain.mail import ParsedMail
from vibecoding_project.domain.matching import match_product, normalize_key
from vibecoding_project.domain.normalize import NormalizedOrder, normalize_order
from vibecoding_project.domain.order_repository import OrderRepository
from vibecoding_project.domain.request import IntakeRequest, RequestStatus
from vibecoding_project.domain.request_repository import RequestRepository

_REPLY_SUBJECT = re.compile(r"^\s*(re|회신)\s*:", re.IGNORECASE)


class Verdict(str, Enum):
    NEW = "new"  # 신규
    AMENDMENT = "amendment"  # 수정
    DUPLICATE = "duplicate"  # 중복


@dataclass(frozen=True)
class Judgement:
    verdict: Verdict
    target_request_id: str | None
    via: str | None  # "reply"(회신 헤더) | "po_number"(발주번호)
    changes: tuple[Change, ...]
    reasons: tuple[str, ...]  # 판정 근거(화면에 보일 문장)
    similarity: Decimal | None  # 새 메일의 줄 중 원 주문에도 있는 줄의 비율. 증거로만 쓴다
    comparable: bool  # 원 주문의 값을 찾아 비교했는가


def judge_incoming(
    requests: RequestRepository,
    orders: OrderRepository,
    *,
    new_request: IntakeRequest,
    mail: ParsedMail,
    new_order: NormalizedOrder,
    products: Sequence[Product],
    learned_aliases: Mapping[str, str] | None = None,
) -> Judgement:
    target, via, reasons = _find_target(requests, new_request, mail, new_order.po_number)
    if target is None:
        if mail.in_reply_to or _REPLY_SUBJECT.match(mail.subject):
            reasons.append("수정 메일로 보이나 이어질 주문을 찾지 못해 신규로 둡니다.")
        return Judgement(Verdict.NEW, None, None, (), tuple(reasons), None, comparable=False)
    matched = [match_product(line.product_name or "", products, learned_aliases).product for line in new_order.lines]
    baseline = _baseline(requests, orders, target, products, learned_aliases)
    if baseline is None:
        reasons.append("원 요청의 값을 찾지 못해 비교하지 못했습니다. 담당자가 확인해 주세요.")
        return Judgement(Verdict.AMENDMENT, target.request_id, via, (), tuple(reasons), None, comparable=False)
    new = from_normalized(new_order, matched)
    changes = diff_orders(baseline, new)
    similarity = _similarity(baseline, new)
    if not changes:
        reasons.append("원 주문과 바뀐 곳이 없어 중복으로 봅니다.")
        return Judgement(Verdict.DUPLICATE, target.request_id, via, (), tuple(reasons), similarity, comparable=True)
    reasons.append(f"원 주문과 바뀐 곳이 {len(changes)}곳 있어 수정으로 봅니다.")
    return Judgement(Verdict.AMENDMENT, target.request_id, via, changes, tuple(reasons), similarity, comparable=True)


def _find_target(
    requests: RequestRepository, new_request: IntakeRequest, mail: ParsedMail, po_number: str | None
) -> tuple[IntakeRequest | None, str | None, list[str]]:
    reasons: list[str] = []
    sender = normalize_key(new_request.sender_address)
    if mail.in_reply_to:
        replied = requests.find_by_message_id(mail.in_reply_to)
        if replied is None:
            reasons.append("회신 헤더가 가리키는 메일을 찾지 못했습니다.")
        elif normalize_key(replied.sender_address) != sender:
            reasons.append("회신 대상 메일의 발신 주소가 달라 잇지 않았습니다.")
        elif replied.status is RequestStatus.REJECTED:
            reasons.append("회신 대상 요청이 반려되어 잇지 않았습니다.")
        else:
            return replied, "reply", [*reasons, "회신 헤더로 원 요청을 찾았습니다."]
    if po_number:
        found = [
            r
            for r in requests.find_by_po_number(new_request.sender_address, po_number)
            if r.request_id != new_request.request_id and r.status is not RequestStatus.REJECTED
        ]
        if found:
            target = max(found, key=lambda r: (r.accepted_at, r.request_id))
            return target, "po_number", [*reasons, f"같은 발신자의 같은 발주번호로 원 요청을 찾았습니다({len(found)}건 중 가장 최근)."]
    return None, None, reasons


def _baseline(
    requests: RequestRepository,
    orders: OrderRepository,
    target: IntakeRequest,
    products: Sequence[Product],
    learned_aliases: Mapping[str, str] | None,
) -> ComparableOrder | None:
    """등록된 주문이 있으면 그 현재 버전, 없으면 원 요청의 가장 최근 성공한 추출값."""
    order = orders.find_by_request(target.request_id)
    if order is not None:
        return from_order_version(order.current_version, {p.id: p.name for p in products})
    for record in reversed(requests.extractions(target.request_id)):
        if record.status != "ok":
            continue
        try:
            normalized = normalize_order(order_from_dict(record.raw_json))
        except ExtractionFormatError:
            return None
        matched = [match_product(line.product_name or "", products, learned_aliases).product for line in normalized.lines]
        return from_normalized(normalized, matched)
    return None


def _similarity(old: ComparableOrder, new: ComparableOrder) -> Decimal | None:
    if not new.lines:
        return None
    known = {line.key for line in old.lines}
    return Decimal(sum(1 for line in new.lines if line.key in known)) / Decimal(len(new.lines))
