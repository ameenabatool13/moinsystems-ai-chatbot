import re

from app.chat.intent import Intent, detect_intent
from app.chat.state import LeadState
from app.core.config import get_settings
from app.leads.service import extract_lead_fields
from app.llm.base import LLMProvider
from app.rag.context import build_context
from app.rag.prompts import (
    UNKNOWN_FALLBACK,
    build_prompt_layers,
)
from app.rag.retriever import retrieve


class ChatOrchestrator:
    def __init__(self, provider: LLMProvider) -> None:
        self.provider = provider

    def _format_answer(self, text: str, record_ids=()) -> str:
        text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text).strip()
        text = re.sub(r"\[Source\s+\d+\]", "", text)
        for record_id in sorted(set(record_ids), key=len, reverse=True):
            text = text.replace(record_id, "")
        if len(text) > 4000:
            text = text[:4000].rsplit(" ", 1)[0].rstrip() + "..."
        return text

    def handle(
        self,
        session_token: str,
        message: str,
        *,
        history: list[dict[str, str]] | None = None,
        lead_state: LeadState | None = None,
        lead_data: dict | None = None,
        telemetry: dict | None = None,
        expected_field: str | None = None,
    ) -> tuple[str, Intent, dict]:
        settings = get_settings()
        intent = detect_intent(message)
        history = history or []
        history = history[-settings.conversation_history_messages:]
        history = [
            {
                "role": turn["role"],
                "content": turn["content"][: settings.conversation_message_max_chars],
            }
            for turn in history
        ]

        lead_state = lead_state or LeadState()
        if lead_state.state != "submitted" and intent in {
            Intent.PRICING_QUOTE,
            Intent.HIGH_BUYING_INTENT,
        }:
            lead_state.state = "collecting"
        if expected_field is None and lead_state.state in {
            "collecting",
            "ready",
            "failed_retryable",
        }:
            expected_field = next(
                iter(
                    field_name
                    for field_name in ("full_name", "email", "contact_number")
                    if not (lead_data or {}).get(field_name)
                ),
                None,
            )
        previously_collected_expected_field = (
            (lead_data or {}).get(expected_field) if expected_field else None
        )
        lead_data = extract_lead_fields(
            message,
            lead_data,
            expected_field=expected_field,
        )
        captured_expected_field = bool(
            expected_field
            and not previously_collected_expected_field
            and lead_data.get(expected_field)
        )
        is_question = "?" in message or bool(
            re.match(
                r"(?i)^(?:how|what|do|can|does|why|when|where|who|is|are)\b",
                message.strip(),
            )
        )
        data_only_reply = captured_expected_field and not is_question
        message_words = message.strip().split()
        normalized_message = " ".join(message_words).casefold()
        invalid_attempt = bool(
            expected_field
            and not captured_expected_field
            and not is_question
            and (
                (
                    expected_field == "email"
                    and (
                        "@" in message
                        or len(message_words) == 1
                        or normalized_message == "not an email"
                    )
                )
                or (
                    expected_field == "contact_number"
                    and (
                        len(re.findall(r"\d", message)) >= 3
                        or len(message_words) == 1
                    )
                )
                or (
                    expected_field == "full_name"
                    and 1 <= len(message_words) <= 4
                    and not re.search(r"\d", message)
                )
            )
        )
        for field_name in ("full_name", "email", "contact_number"):
            if lead_data.get(field_name):
                lead_state.collected_fields.add(field_name)
        if (
            lead_state.state != "submitted"
            and lead_state.collected_fields.issuperset({"full_name", "email", "contact_number"})
            and lead_state.state != "failed_retryable"
        ):
            lead_state.state = "ready"
        lead_state_data = lead_state.as_dict()

        field_prompts = {
            "full_name": "Please share your full name.",
            "email": "What email address should the team use to follow up?",
            "contact_number": "What contact number can the team reach you on?",
        }
        invalid_attempt_replies = {
            "email": "That email doesn't look valid. Could you share the address the team should use to follow up?",
            "contact_number": "That number doesn't look valid. Could you share a contact number, including the country code if outside Pakistan?",
            "full_name": "Could you share your full name so the team knows who to contact?",
        }
        missing_fields = lead_state.as_dict()["missing_fields"]
        if invalid_attempt:
            final_intent = intent
            reply = invalid_attempt_replies[expected_field]
            if telemetry is not None:
                telemetry["retrieval_count"] = 0
                telemetry["tool_outcome"] = "lead_invalid"
        elif data_only_reply:
            final_intent = intent
            acknowledgement = (
                f"Thanks, {lead_data['full_name'].split()[0]}."
                if expected_field == "full_name"
                else "Thanks."
            )
            reply = acknowledgement
            if missing_fields:
                reply += " " + field_prompts[missing_fields[0]]
            if telemetry is not None:
                telemetry["retrieval_count"] = 0
                telemetry["tool_outcome"] = "lead_data"
        else:
            retrieval = retrieve(message, history=history)
            if telemetry is not None:
                telemetry["retrieval_count"] = len(retrieval.chunks)
            if retrieval.no_context:
                final_intent = Intent.FALLBACK
                reply = UNKNOWN_FALLBACK
                if lead_state.state == "idle" and missing_fields:
                    field_labels = {
                        "full_name": "your name",
                        "email": "your email",
                        "contact_number": "your contact number",
                    }
                    labels = [field_labels[field] for field in missing_fields]
                    if len(labels) == 1:
                        requested_fields = labels[0]
                    else:
                        requested_fields = ", ".join(labels[:-1]) + f", and {labels[-1]}"
                    reply += f" Would you like to share {requested_fields}?"
                elif lead_state.state == "collecting" and missing_fields:
                    reply += " " + field_prompts[missing_fields[0]]
                if telemetry is not None:
                    telemetry["tool_outcome"] = "fallback"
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
                try:
                    text, _ = self.provider.generate(
                        messages,
                        max_tokens=settings.llm_max_tokens,
                        temperature=settings.llm_temperature,
                        timeout=settings.llm_timeout_seconds,
                    )
                except Exception:
                    if telemetry is not None:
                        telemetry["tool_outcome"] = "failed"
                    raise
                if telemetry is not None:
                    telemetry["tool_outcome"] = "success"
                reply = self._format_answer(
                    text, (chunk.record_id for chunk in retrieval.chunks)
                )

            if lead_state.state == "collecting" and not retrieval.no_context:
                missing = lead_state.as_dict()["missing_fields"]
                if missing:
                    reply = reply.rstrip() + " " + field_prompts[missing[0]]

        return reply, final_intent, lead_state_data
