import json

import anthropic

from vibecoding_project.adapters.order_prompt import ORDER_SCHEMA, ORDER_SYSTEM
from vibecoding_project.domain.order_extraction import ModelUnavailableError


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
                system=ORDER_SYSTEM,
                messages=[{"role": "user", "content": prompt}],
                output_config={"effort": "low", "format": {"type": "json_schema", "schema": ORDER_SCHEMA}},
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
