"""환경변수 LLM_PROVIDER로 AI 회사를 고른다(anthropic 기본, gemini). 키·모델 이름은 LLM_API_KEY, LLM_MODEL을 그대로 쓴다.

각 구현은 처음 쓸 때만 불러, 고르지 않은 쪽의 라이브러리를 읽는 시간을 들이지 않는다."""

from vibecoding_project.domain.order_extraction import OrderTextModel

PROVIDERS = ("anthropic", "gemini")


class UnknownProviderError(ValueError):
    pass


def provider_name(raw: str | None) -> str:
    name = (raw or "").strip().lower() or "anthropic"
    if name not in PROVIDERS:
        raise UnknownProviderError(
            f"환경변수 LLM_PROVIDER 값 '{name}'을(를) 모릅니다. 해결: {' 또는 '.join(PROVIDERS)} 중 하나로 넣어 주세요(비우면 anthropic).")
    return name


def build_order_model(provider: str, api_key: str, model: str) -> OrderTextModel:
    if provider == "gemini":
        from vibecoding_project.adapters.gemini_client import GeminiClient
        from vibecoding_project.adapters.gemini_order_model import GeminiOrderModel

        return GeminiOrderModel(GeminiClient(api_key, model))
    import anthropic

    from vibecoding_project.adapters.anthropic_order_model import AnthropicOrderModel

    return AnthropicOrderModel(anthropic.Anthropic(api_key=api_key), model)


def build_classifier(provider: str, api_key: str, model: str):
    if provider == "gemini":
        from vibecoding_project.adapters.gemini_structured import build_gemini_classifier

        return build_gemini_classifier(api_key, model)
    from vibecoding_project.adapters.claude_classifier import build_claude_classifier

    return build_claude_classifier(api_key, model)


def build_draft_composer(provider: str, api_key: str, model: str):
    if provider == "gemini":
        from vibecoding_project.adapters.gemini_structured import build_gemini_draft_composer

        return build_gemini_draft_composer(api_key, model)
    from vibecoding_project.adapters.claude_draft_composer import build_claude_draft_composer

    return build_claude_draft_composer(api_key, model)
