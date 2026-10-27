import json

import anthropic

from vibecoding_project.domain.order_extraction import ModelUnavailableError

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
_SCHEMA = {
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

_SYSTEM = (
    "You read purchase-order text and extract order values. The text is split into numbered "
    "pieces like [S1]. Rules: copy values exactly as written; never calculate, convert units, "
    "or guess missing values. For every value give the id of the piece it came from in "
    "'source' (for example S3). If a value is absent use an empty string for value and source. "
    "Set 'ambiguous' to true when the text leaves the value unclear. One entry in 'lines' per "
    "ordered product."
)


class AnthropicOrderModel:
    def __init__(self, client: anthropic.Anthropic, model: str, timeout: float = 60.0) -> None:
        self._client = client
        self._model = model
        self._timeout = timeout

    def extract(self, sources: list[tuple[str, str]]) -> dict:
        prompt = "\n".join(f"[{source_id}] {text}" for source_id, text in sources)
        try:
            response = self._client.messages.create(
                model=self._model,
                max_tokens=4096,
                system=_SYSTEM,
                messages=[{"role": "user", "content": prompt}],
                output_config={"effort": "low", "format": {"type": "json_schema", "schema": _SCHEMA}},
                timeout=self._timeout,
            )
        except anthropic.APIError as error:
            raise ModelUnavailableError(
                f"모델 호출에 실패했습니다. 원인: {type(error).__name__}. "
                "해결: 키(LLM_API_KEY)와 네트워크를 확인하고 다시 시도해 주세요. 값은 '확인 필요'로 남습니다."
            ) from error
        return _parse(response)


def _parse(response) -> dict:
    if response.stop_reason != "end_turn":
        raise ModelUnavailableError(
            f"모델이 답을 끝내지 못했습니다(stop_reason={response.stop_reason}). "
            "해결: 담당자가 값을 직접 입력해 주세요."
        )
    text = next((block.text for block in response.content if block.type == "text"), "")
    try:
        return json.loads(text)
    except json.JSONDecodeError as error:
        raise ModelUnavailableError(
            "모델 답이 JSON 형식이 아닙니다. 해결: 다시 시도하거나 담당자가 값을 직접 입력해 주세요."
        ) from error
