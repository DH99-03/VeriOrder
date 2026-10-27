"""추출 결과(ExtractedOrder)와 저장 형식(fixtures/extraction/extraction.schema.json)의 변환.

저장 형식은 동현이 확정했다. 헤더 칸이 최상위에 평평하게 놓이고, 칸마다 {value, source, ambiguous}다.
근거 위치에는 kind와 location만 있다(원문 일부는 저장하지 않는다).
"""

from vibecoding_project.domain.extraction import (
    ExtractedField,
    ExtractedLine,
    ExtractedOrder,
    SourceRef,
)

_HEADER_KEYS = ("sender_address", "po_number", "ship_to", "desired_date", "currency")
_LINE_KEYS = ("product_name", "quantity", "unit", "unit_price")
_KINDS = ("header", "body", "xlsx", "pdf")
_IGNORED_TOP_LEVEL = {"_fixture"}  # 시험 자료의 설명 칸


class ExtractionFormatError(ValueError):
    """저장 형식과 맞지 않는 추출 JSON. 위치·원인·해결 힌트를 담는다."""


def order_to_dict(order: ExtractedOrder) -> dict:
    data = {key: _field_to_dict(getattr(order, key)) for key in _HEADER_KEYS}
    data["lines"] = [
        {key: _field_to_dict(getattr(line, key)) for key in _LINE_KEYS} for line in order.lines
    ]
    return data


def order_from_dict(data: object) -> ExtractedOrder:
    if not isinstance(data, dict):
        raise _error("최상위", "객체(JSON object)가 아닙니다")
    _check_keys(data, set(_HEADER_KEYS) | {"lines"} | _IGNORED_TOP_LEVEL, set(_HEADER_KEYS) | {"lines"}, "최상위")
    if not isinstance(data["lines"], list):
        raise _error("lines", "목록이 아닙니다")
    header = {key: _field_from_dict(data[key], key) for key in _HEADER_KEYS}
    lines = tuple(_line_from_dict(raw, number) for number, raw in enumerate(data["lines"], start=1))
    return ExtractedOrder(lines=lines, **header)


def _field_to_dict(field: ExtractedField) -> dict:
    source = None
    if field.source is not None:
        source = {"kind": field.source.kind, "location": field.source.location}
    return {"value": field.value, "source": source, "ambiguous": field.ambiguous}


def _line_from_dict(raw: object, number: int) -> ExtractedLine:
    where = f"lines[{number}]"
    if not isinstance(raw, dict):
        raise _error(where, "객체가 아닙니다")
    _check_keys(raw, set(_LINE_KEYS), set(_LINE_KEYS), where)
    return ExtractedLine(**{key: _field_from_dict(raw[key], f"{where}.{key}") for key in _LINE_KEYS})


def _field_from_dict(raw: object, where: str) -> ExtractedField:
    if not isinstance(raw, dict):
        raise _error(where, "{value, source, ambiguous} 객체가 아닙니다")
    _check_keys(raw, {"value", "source", "ambiguous"}, {"value", "source", "ambiguous"}, where)
    value, source, ambiguous = raw["value"], raw["source"], raw["ambiguous"]
    if value is not None and not isinstance(value, str):
        raise _error(where, "value는 문자열이거나 null이어야 합니다(변환은 코드가 합니다)")
    if not isinstance(ambiguous, bool):
        raise _error(where, "ambiguous는 true 또는 false여야 합니다")
    if value is None and source is not None:
        raise _error(where, "값이 없는데 근거 위치가 있습니다(모순)")
    return ExtractedField(value, _source_from_dict(source, where), ambiguous)


def _source_from_dict(raw: object, where: str) -> SourceRef | None:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise _error(where, "source가 객체나 null이 아닙니다")
    _check_keys(raw, {"kind", "location"}, {"kind", "location"}, f"{where}.source")
    if raw["kind"] not in _KINDS:
        raise _error(where, f"source의 kind는 {', '.join(_KINDS)} 중 하나여야 합니다")
    if not isinstance(raw["location"], str) or not raw["location"]:
        raise _error(where, "source의 location이 비어 있습니다")
    return SourceRef(raw["kind"], raw["location"])


def _check_keys(raw: dict, allowed: set[str], required: set[str], where: str) -> None:
    missing = sorted(required - set(raw))
    if missing:
        raise _error(where, f"빠진 칸이 있습니다: {', '.join(missing)}")
    unknown = sorted(set(raw) - allowed)
    if unknown:
        raise _error(where, f"정해지지 않은 칸이 있습니다: {', '.join(unknown)}")


def _error(where: str, cause: str) -> ExtractionFormatError:
    return ExtractionFormatError(
        f"추출 JSON의 {where}을(를) 읽지 못했습니다. 원인: {cause}. "
        "해결: 저장 형식(fixtures/extraction/extraction.schema.json)과 맞는지 확인해 주세요."
    )
