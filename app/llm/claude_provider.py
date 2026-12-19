import time

from anthropic import (
    Anthropic,
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
)

from app.core.config import get_settings
from app.llm.base import LLMProvider, LLMProviderError, LLMUsage


class AnthropicProvider(LLMProvider):
    def generate(self, messages, *, max_tokens, temperature, timeout):
        settings = get_settings()
        if not settings.anthropic_api_key:
            raise LLMProviderError("LLM is unavailable")

        try:
            client = Anthropic(
                api_key=settings.anthropic_api_key,
                timeout=timeout,
                max_retries=0,
            )
        except Exception:
            raise LLMProviderError("LLM is unavailable") from None
        system_parts = [m["content"] for m in messages if m["role"] == "system"]
        conversation = [m for m in messages if m["role"] != "system"]
        retries = max(0, min(settings.llm_max_retries, 3))
        for attempt in range(retries + 1):
            try:
                response = client.messages.create(
                    model=settings.anthropic_model,
                    system="\n\n".join(system_parts),
                    messages=conversation,
                    max_tokens=max_tokens,
                    temperature=temperature,
                )
                text = "".join(
                    block.text for block in response.content if getattr(block, "type", None) == "text"
                ).strip()
                usage = response.usage
                return text, LLMUsage(
                    input_tokens=getattr(usage, "input_tokens", 0) or 0,
                    output_tokens=getattr(usage, "output_tokens", 0) or 0,
                )
            except Exception as exc:
                transient = isinstance(
                    exc, (APIConnectionError, APITimeoutError)
                ) or (isinstance(exc, APIStatusError) and exc.status_code >= 500)
                if not transient or attempt >= retries:
                    raise LLMProviderError("LLM is unavailable") from None
                time.sleep(min(2**attempt, 4))
