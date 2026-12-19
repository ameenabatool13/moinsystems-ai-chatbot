import re
from collections import defaultdict

from app.chat.intent import Intent, detect_intent
from app.chat.state import LeadState
from app.core.config import get_settings
from app.llm.base import LLMProvider
from app.rag.context import build_context
from app.rag.prompts import TOOL_POLICY, UNKNOWN_FALLBACK, build_prompt_layers
from app.rag.retriever import retrieve


class ChatOrchestrator:
    def __init__(self, provider: LLMProvider) -> None:
        self.provider = provider
        self._history: dict[str, list[dict[str, str]]] = defaultdict(list)
        self._lead_states: dict[str, LeadState] = defaultdict(LeadState)

    def _format_answer(self, text: str) -> str:
        text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text).strip()
        text = re.sub(r"\[Source\s+\d+\]", "", text)
        text = re.sub(r"\b(?:[a-z]+_)?\d{3,}\b", "", text)
        if len(text) > 4000:
            text = text[:4000].rsplit(" ", 1)[0].rstrip() + "..."
        return text

    def handle(self, session_token: str, message: str) -> tuple[str, Intent, dict]:
        settings = get_settings()
        intent = detect_intent(message)
        history = self._history[session_token][-settings.conversation_history_messages:]
        history = [
            {
                "role": turn["role"],
                "content": turn["content"][: settings.conversation_message_max_chars],
            }
            for turn in history
        ]

        lead_state = self._lead_states[session_token]
        if intent == Intent.PRICING_QUOTE:
            lead_state.state = "collecting"
        lead_state_data = lead_state.as_dict()

        retrieval = retrieve(message, history=history)
        if retrieval.no_context:
            final_intent = Intent.FALLBACK
            reply = UNKNOWN_FALLBACK
        else:
            final_intent = intent
            context = build_context(retrieval.chunks)
            if intent == Intent.PRICING_QUOTE:
                context_text = context.text + "\n\nPricing guidance: Pricing depends on project scope. Do not name a price."
            else:
                context_text = context.text
            messages = build_prompt_layers(
                knowledge=context_text,
                conversation=history,
                intent=intent.value,
                lead_state=lead_state_data,
                user_message=message,
            )
            text, _ = self.provider.generate(
                messages,
                max_tokens=settings.llm_max_tokens,
                temperature=settings.llm_temperature,
                timeout=settings.llm_timeout_seconds,
            )
            reply = self._format_answer(text)

        self._history[session_token].append({"role": "user", "content": message})
        self._history[session_token].append({"role": "assistant", "content": reply})
        return reply, final_intent, lead_state_data
