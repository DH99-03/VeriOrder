"""Gemini API(generateContent)를 구조화 출력(JSON Schema)으로 부르는 작은 호출기.

새 라이브러리 없이 표준 urllib로 부른다(Vercel 함수 크기를 늘리지 않으려고). 키는 주소가 아니라 머리글(x-goog-api-key)에 실어
요청 주소가 로그에 남아도 키가 드러나지 않게 하고, 오류 문구에도 키를 넣지 않는다."""

import json
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence

BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"

Transport = Callable[[str, dict[str, str], bytes, float], tuple[int, bytes]]


class GeminiError(Exception):
    """Gemini 호출이나 답 읽기에 실패했다. 문구에는 원인만 담고 키는 담지 않는다."""


def _urllib_transport(url: str, headers: dict[str, str], body: bytes, timeout: float) -> tuple[int, bytes]:
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


class GeminiClient:
    def __init__(self, api_key: str, model: str, *, transport: Transport | None = None, timeout: float = 60.0) -> None:
        self._api_key = api_key
        self._model = model
        self._transport = transport or _urllib_transport
        self._timeout = timeout

    def generate_json(self, system: str, turns: Sequence[tuple[str, str]], schema: dict) -> object:
        """turns: (역할, 글) 목록. 역할은 user 또는 model. 답을 JSON으로 읽어 돌려준다."""
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": role, "parts": [{"text": text}]} for role, text in turns],
            "generationConfig": {"responseMimeType": "application/json", "responseJsonSchema": schema},
        }
        headers = {"x-goog-api-key": self._api_key, "Content-Type": "application/json"}
        url = f"{BASE_URL}/{self._model}:generateContent"
        try:
            status, raw = self._transport(url, headers, json.dumps(body).encode("utf-8"), self._timeout)
        except OSError as error:
            raise GeminiError(f"Gemini에 연결하지 못했습니다({type(error).__name__}).") from error
        if status != 200:
            raise GeminiError(f"Gemini가 HTTP {status} {_error_status(raw)}로 거절했습니다.")
        return _answer_json(raw)


def _error_status(raw: bytes) -> str:
    try:
        return str(json.loads(raw or b"{}").get("error", {}).get("status", ""))
    except (ValueError, AttributeError):
        return ""


def _answer_json(raw: bytes) -> object:
    try:
        candidate = json.loads(raw)["candidates"][0]
    except (ValueError, KeyError, IndexError, TypeError) as error:
        raise GeminiError("Gemini 답에 내용이 없습니다(차단되었을 수 있습니다).") from error
    if candidate.get("finishReason") != "STOP":
        raise GeminiError(f"Gemini가 답을 끝내지 못했습니다(finishReason={candidate.get('finishReason')}).")
    text = "".join(part.get("text", "") for part in candidate.get("content", {}).get("parts", []))
    try:
        return json.loads(text)
    except ValueError as error:
        raise GeminiError("Gemini 답이 JSON 형식이 아닙니다.") from error
