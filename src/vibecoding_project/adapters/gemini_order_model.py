"""OrderTextModel의 Gemini 구현. 스키마와 규칙(시스템 문장)은 Claude 구현과 같은 order_prompt를 쓴다."""

from vibecoding_project.adapters.gemini_client import GeminiClient, GeminiError
from vibecoding_project.adapters.order_prompt import ORDER_SCHEMA, ORDER_SYSTEM
from vibecoding_project.domain.order_extraction import ModelUnavailableError


class GeminiOrderModel:
    def __init__(self, client: GeminiClient) -> None:
        self._client = client

    def extract(self, sources: list[tuple[str, str]]) -> dict:
        prompt = "\n".join(f"[{source_id}] {text}" for source_id, text in sources)
        try:
            answer = self._client.generate_json(ORDER_SYSTEM, [("user", prompt)], ORDER_SCHEMA)
        except GeminiError as error:
            raise ModelUnavailableError(
                f"모델 호출에 실패했습니다. 원인: {error} "
                "해결: 키(LLM_API_KEY)·모델(LLM_MODEL)과 네트워크를 확인하고 다시 시도해 주세요. 값은 '확인 필요'로 남습니다."
            ) from error
        if not isinstance(answer, dict):
            raise ModelUnavailableError("모델 답의 모양이 주문 형식이 아닙니다. 해결: 다시 시도하거나 담당자가 값을 직접 입력해 주세요.")
        return _clean_sources(answer)


def _clean_sources(node):
    """Gemini는 근거 번호를 '[S1]'처럼 대괄호째 돌려줄 때가 있다. 도메인은 'S1'로 조각을 찾으므로 벗긴다."""
    if isinstance(node, list):
        return [_clean_sources(item) for item in node]
    if not isinstance(node, dict):
        return node
    cleaned = {key: _clean_sources(value) for key, value in node.items()}
    if isinstance(cleaned.get("source"), str):
        cleaned["source"] = cleaned["source"].strip().strip("[]").strip()
    return cleaned
