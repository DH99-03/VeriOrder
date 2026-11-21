"""챗봇 분류기·초안 작성기가 쓰는 '구조화 출력 실행기'의 Gemini 구현.

ClaudeClassifier·ClaudeDraftComposer는 invoke(메시지 목록)만 부르므로, 같은 모양의 객체를 넘기면 프롬프트·검증·오류 처리를
그대로 쓴다. 메시지 역할은 langchain식(system/human/ai)으로 오고 Gemini식(user/model)으로 바꿔 보낸다."""

from collections.abc import Sequence

from pydantic import BaseModel

from vibecoding_project.adapters.claude_classifier import ClaudeClassifier
from vibecoding_project.adapters.claude_classifier import _Schema as ClassifierSchema
from vibecoding_project.adapters.claude_draft_composer import ClaudeDraftComposer
from vibecoding_project.adapters.claude_draft_composer import _Schema as DraftSchema
from vibecoding_project.adapters.gemini_client import GeminiClient

_ROLES = {"human": "user", "ai": "model"}


class GeminiStructured:
    def __init__(self, client: GeminiClient, schema: type[BaseModel]) -> None:
        self._client = client
        self._schema = schema.model_json_schema()

    def invoke(self, messages: Sequence[tuple[str, str]]) -> object:
        system = "\n\n".join(text for role, text in messages if role == "system")
        turns = [(_ROLES[role], text) for role, text in messages if role != "system"]
        return self._client.generate_json(system, turns, self._schema)


def build_gemini_classifier(api_key: str, model: str, *, timeout: float = 20.0) -> ClaudeClassifier:
    return ClaudeClassifier(GeminiStructured(GeminiClient(api_key, model, timeout=timeout), ClassifierSchema))


def build_gemini_draft_composer(api_key: str, model: str, *, timeout: float = 30.0) -> ClaudeDraftComposer:
    return ClaudeDraftComposer(GeminiStructured(GeminiClient(api_key, model, timeout=timeout), DraftSchema))
