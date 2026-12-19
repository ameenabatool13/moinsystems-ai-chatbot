from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class LLMUsage:
    input_tokens: int = 0
    output_tokens: int = 0


class LLMProviderError(Exception):
    """Safe internal provider exception. Provider details must not be exposed."""


class LLMProvider(ABC):
    @abstractmethod
    def generate(
        self,
        messages: list[dict[str, str]],
        *,
        max_tokens: int,
        temperature: float,
        timeout: float,
    ) -> tuple[str, LLMUsage]:
        raise NotImplementedError


class FakeLLMProvider(LLMProvider):
    def __init__(self, reply: str = "") -> None:
        self.reply = reply

    def generate(
        self,
        messages: list[dict[str, str]],
        *,
        max_tokens: int,
        temperature: float,
        timeout: float,
    ) -> tuple[str, LLMUsage]:
        if self.reply:
            return self.reply, LLMUsage(0, 0)
        knowledge = next(
            (m["content"] for m in messages if m["role"] == "system" and "[Source" in m["content"]),
            "",
        )
        if knowledge:
            return "Based on the available information, we can help with that. Please share a few details if you want a tailored next step.", LLMUsage(0, 0)
        return "I don't have confirmed information on that.", LLMUsage(0, 0)
