import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from uuid import UUID

from vibecoding_project.adapters.supabase_rest import SupabaseError
from vibecoding_project.adapters.supabase_rw import SupabaseRw
from vibecoding_project.domain.chat import AgreementKind
from vibecoding_project.domain.roles import Role
from vibecoding_project.entrypoints.auth import Caller, require_role
from vibecoding_project.entrypoints.http import HttpError, HttpRequest, HttpResponse, json_body

MAX_SUMMARY_CHARS = 300  # 가정: 한 줄 설명의 상한
MAX_EVIDENCE_CHARS = 2000
_NEEDS_VALUE = (AgreementKind.UNIT_PRICE, AgreementKind.QUANTITY, AgreementKind.DELIVERY_DATE)


@dataclass(frozen=True)
class AgreementDependencies:
    authenticate: Callable[[str | None], Caller]
    as_caller: Callable[[Caller], SupabaseRw]  # 로그인한 사용자의 토큰으로 DB를 부른다(서버 키가 아니다)


def save_agreement(request: HttpRequest, deps: AgreementDependencies) -> HttpResponse:
    """일반 사용자가 근거 메일을 보고 확인한 합의 사실을 저장한다. 같은 거래처·품목·종류의 이전 값은 DB가 '대체됨'으로 바꾼다.

    AI·챗봇은 이 길을 쓰지 않는다. 호출한 사람의 토큰으로 DB 함수 record_agreement를 불러 DB가 역할을 한 번 더 확인한다."""
    if request.method != "POST":
        raise HttpError(405, "허용하지 않는 방식입니다. 해결: POST로 요청해 주세요.")
    caller = deps.authenticate(request.headers.get("authorization"))
    require_role(caller, (Role.GENERAL,), "합의 사실을 저장")
    args = _arguments(json_body(request))
    client = deps.as_caller(caller)
    _check_source(client, args)
    try:
        row = client.rpc("record_agreement", args)
    except SupabaseError as error:
        raise _http_error(error) from error
    row = row[0] if isinstance(row, list) and row else row
    return HttpResponse(200, {"agreement": _agreement(row)})


def _check_source(client: SupabaseRw, args: dict) -> None:
    """근거 메일이 본인 접수 건의 것인지 확인한다. 사용자 토큰으로 읽으므로 남의 메일은 DB의 행 단위 권한 때문에 보이지 않는다."""
    if not client.select("mail_messages", select="id", id=f"eq.{args['p_source_mail_id']}"):
        raise HttpError(404, "근거 메일을 찾을 수 없습니다. 원인: 없는 메일이거나 본인이 접수한 메일이 아닙니다. 해결: 본인 접수 건의 원문 메일에서 저장해 주세요.")
    request_id = args["p_request_id"]
    if request_id and not client.select("requests", select="id", id=f"eq.{request_id}", mail_message_id=f"eq.{args['p_source_mail_id']}"):
        raise HttpError(422, "접수 건과 근거 메일이 맞지 않습니다. 원인: request_id가 이 근거 메일의 접수 건이 아닙니다. 해결: 같은 접수 건의 메일을 근거로 골라 주세요.")


def _http_error(error: SupabaseError) -> Exception:
    if error.reason == "forbidden" or error.code == "42501":
        return HttpError(403, "DB가 이 저장을 거부했습니다. 원인: 일반(영업지원팀) 계정만, 본인 접수 건에서만 저장할 수 있습니다. 해결: 계정과 접수 건을 확인해 주세요.")
    if error.code == "23503":
        return HttpError(422, "저장하지 못했습니다. 원인: 거래처·상품·근거 메일 중 DB에 없는 것이 있습니다. 해결: 확인 화면에서 다시 골라 주세요.")
    if error.code in ("23514", "23502", "22P02", "22007", "22003"):
        return HttpError(422, "저장하지 못했습니다. 원인: 값이 조건에 맞지 않습니다(값 또는 날짜 형식, 설명). 해결: 입력한 값을 확인해 주세요.")
    return error  # 알 수 없는 DB 오류는 삼키지 않는다(응답에는 일반 문구만 나간다)


def _arguments(body: dict) -> dict:
    kind = _kind(body.get("kind"))
    number, day = _number(body.get("value_number")), _day(body.get("value_date"), "value_date")
    if kind in _NEEDS_VALUE and number is None and day is None:
        raise _bad("value_number 또는 value_date가 없습니다", "단가·수량은 숫자, 납기는 날짜를 넣어 주세요")
    summary = body.get("summary")
    if not isinstance(summary, str) or not summary.strip() or len(summary.strip()) > MAX_SUMMARY_CHARS:
        raise _bad(f"summary가 비었거나 {MAX_SUMMARY_CHARS}자를 넘습니다", "근거 메일을 보고 한 줄로 적어 주세요")
    return {
        "p_customer_id": _uuid(body.get("customer_id"), "customer_id"),
        "p_product_id": _uuid(body.get("product_id"), "product_id", optional=True),
        "p_kind": kind.value, "p_value_number": number, "p_value_date": day,
        "p_unit": _optional_text(body.get("unit")), "p_currency": _optional_text(body.get("currency")),
        "p_summary": summary.strip(), "p_effective_from": _day(body.get("effective_from"), "effective_from"),
        "p_source_mail_id": _uuid(body.get("source_mail_id"), "source_mail_id"),
        "p_request_id": _uuid(body.get("request_id"), "request_id", optional=True),
        "p_evidence": _evidence(body.get("evidence")),
    }


def _kind(value) -> AgreementKind:
    try:
        return AgreementKind(value)
    except ValueError as error:
        raise _bad("kind가 단가·수량·납기·기타(unit_price, quantity, delivery_date, other)가 아닙니다", "종류를 골라 주세요") from error


def _number(value) -> str | None:
    if value is None:
        return None
    try:
        if not isinstance(value, str):
            raise InvalidOperation
        number = Decimal(value)
        if not number.is_finite() or number < 0:
            raise InvalidOperation
    except InvalidOperation as error:  # 숫자는 문자열로 받는다(소수 정밀도). 음수와 float는 거부한다
        raise _bad("value_number가 0 이상의 숫자 문자열이 아닙니다", "값을 확인해 주세요") from error
    return value


def _day(value, name: str) -> str | None:
    if value is None:
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except (TypeError, ValueError) as error:
        raise _bad(f"{name}가 YYYY-MM-DD 형식이 아닙니다", "날짜를 확인해 주세요") from error


def _uuid(value, name: str, optional: bool = False) -> str | None:
    if value is None and optional:
        return None
    try:
        return str(UUID(value))
    except (TypeError, ValueError, AttributeError) as error:
        raise _bad(f"{name}가 없거나 id 형식이 아닙니다", "확인 화면에서 고른 값을 보내 주세요") from error


def _optional_text(value) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _evidence(value) -> dict:
    if value is None:
        return {}
    if not isinstance(value, dict) or len(json.dumps(value, ensure_ascii=False)) > MAX_EVIDENCE_CHARS:
        raise _bad(f"evidence가 객체가 아니거나 {MAX_EVIDENCE_CHARS}자를 넘습니다", "근거 위치(source, location)만 짧게 보내 주세요")
    return value


def _bad(cause: str, hint: str) -> HttpError:
    return HttpError(400, f"요청 값이 맞지 않습니다. 원인: {cause}. 해결: {hint}.")


def _agreement(row: dict) -> dict:
    keys = ("id", "customer_id", "product_id", "kind", "value_number", "value_date", "unit", "currency", "summary", "state",
            "source_mail_id", "request_id", "effective_from", "created_at")
    return {key: (str(row[key]) if key == "value_number" and row.get(key) is not None else row.get(key)) for key in keys}
