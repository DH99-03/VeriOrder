"""주문 추출에 쓰는 응답 스키마와 규칙 문장. AI 회사(Claude, Gemini)가 달라도 같은 규칙으로 답하게 한 곳에 둔다.

라이브러리를 읽지 않는 순수 값이라, 어느 회사를 골라도 다른 회사의 라이브러리를 불러오지 않는다."""

_FIELD = {
    "type": "object",
    "properties": {
        "value": {"type": "string"},
        "source": {"type": "string"},
        "ambiguous": {"type": "boolean"},
    },
    "required": ["value", "source", "ambiguous"],
    "additionalProperties": False,
}
_LINE_KEYS = ("product_name", "quantity", "unit", "unit_price")
_HEADER_KEYS = ("po_number", "ship_to", "desired_date", "currency")
ORDER_SCHEMA = {
    "type": "object",
    "properties": {
        **{key: _FIELD for key in _HEADER_KEYS},
        "lines": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {key: _FIELD for key in _LINE_KEYS},
                "required": list(_LINE_KEYS),
                "additionalProperties": False,
            },
        },
    },
    "required": [*_HEADER_KEYS, "lines"],
    "additionalProperties": False,
}

ORDER_SYSTEM = (
    "You read purchase-order text and extract order values. The text is split into numbered "
    "pieces like [S1]. Rules: copy values exactly as written; never calculate, convert units, "
    "or guess missing values. For every value give the id of the piece it came from in "
    "'source' (for example S3). If a value is absent use an empty string for value and source. "
    "Set 'ambiguous' to true when the text leaves the value unclear. One entry in 'lines' per "
    "ordered product."
)
