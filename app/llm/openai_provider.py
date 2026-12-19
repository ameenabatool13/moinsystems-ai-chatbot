import time

from openai import APIConnectionError, APIStatusError, APITimeoutError, OpenAI

from app.core.config import get_settings
from app.llm.base import LLMProvider, LLMProviderError, LLMUsage


class OpenAIProvider(LLMProvider):
    def generate(self, messages, *, max_tokens, temperature, timeout):
        settings = get_settings()
        if not settings.openai_api_key:
            raise LLMProviderError("LLM is unavailable")

        retries = max(0, min(settings.llm_max_retries, 3))
        try:
            client = OpenAI(
                api_key=settings.openai_api_key,
                timeout=timeout,
                max_retries=0,
            )
        except Exception:
            raise LLMProviderError("LLM is unavailable") from None
        for attempt in range(retries + 1):
            try:
                response = client.chat.completions.create(
                    model=settings.openai_model,
                    messages=messages,
                    max_tokens=max_tokens,
                    temperature=temperature,
                    timeout=timeout,
                )
                choice = response.choices[0]
                usage = response.usage
                return (choice.message.content or "").strip(), LLMUsage(
                    input_tokens=getattr(usage, "prompt_tokens", 0) or 0,
                    output_tokens=getattr(usage, "completion_tokens", 0) or 0,
                )
            except Exception as exc:
                transient = isinstance(
                    exc, (APIConnectionError, APITimeoutError)
                ) or (isinstance(exc, APIStatusError) and exc.status_code >= 500)
                if transient and attempt < retries:
                    time.sleep(min(2**attempt, 4))
                    continue
                raise LLMProviderError("LLM is unavailable") from None

        raise LLMProviderError("LLM is unavailable")
