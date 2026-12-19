from app.core.config import get_settings
from app.llm.base import LLMProvider
from app.llm.base import FakeLLMProvider


def get_llm_provider() -> LLMProvider:
    settings = get_settings()
    if settings.llm_provider == "fake":
        return FakeLLMProvider()
    if settings.llm_provider == "anthropic":
        from app.llm.claude_provider import AnthropicProvider
        return AnthropicProvider()
    from app.llm.openai_provider import OpenAIProvider
    return OpenAIProvider()
