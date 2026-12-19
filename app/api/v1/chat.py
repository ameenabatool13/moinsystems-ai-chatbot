from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.sessions import InvalidSessionError, load_active_session
from app.chat.orchestrator import ChatOrchestrator
from app.chat.state import LeadState
from app.core.config import get_settings
from app.db.models import ChatMessage
from app.db.session import get_engine
from app.leads.service import (
    extract_lead_fields,
    missing_required_fields,
    notify_lead,
    update_lead,
)
from app.leads.validation import LeadCapture
from app.chat.intent import Intent, detect_intent
from app.llm.base import LLMProviderError
from app.llm.factory import get_llm_provider
from app.schemas.chat import ChatMessageRequest, ChatMessageResponse

router = APIRouter(tags=["chat"])
_orchestrator: ChatOrchestrator | None = None


def get_orchestrator() -> ChatOrchestrator:
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = ChatOrchestrator(get_llm_provider())
    return _orchestrator


@router.post("/chat/messages", response_model=ChatMessageResponse)
def send_chat_message(payload: ChatMessageRequest, request: Request):
    request_id = getattr(request.state, "request_id", str(uuid4()))
    request.state.intent = "unknown"
    request.state.retrieval_count = 0
    request.state.tool_outcome = "pending"
    telemetry = {}
    try:
        with Session(get_engine()) as db:
            try:
                session = load_active_session(db, payload.session_token, for_update=True)
            except InvalidSessionError:
                raise HTTPException(status_code=401, detail="Unknown or expired session.")

            if payload.source_page:
                session.source_page = payload.source_page

            history_rows = db.scalars(
                select(ChatMessage)
                .where(ChatMessage.session_id == session.id)
                .order_by(ChatMessage.created_at.desc())
                .limit(get_settings().conversation_history_messages)
            ).all()
            history = [
                {"role": row.role, "content": row.content}
                for row in reversed(history_rows)
            ]
            lead_state = LeadState.from_dict(session.lead_state)
            lead_data = dict(session.lead_data or {})
            expected_field = None
            starts_collection = detect_intent(payload.message) in {
                Intent.PRICING_QUOTE,
                Intent.HIGH_BUYING_INTENT,
            }
            if lead_state.state in {
                "collecting",
                "ready",
                "failed_retryable",
            } or starts_collection:
                expected_field = next(iter(missing_required_fields(lead_data)), None)

            reply, intent, _ = get_orchestrator().handle(
                payload.session_token,
                payload.message,
                history=history,
                lead_state=lead_state,
                lead_data=lead_data,
                telemetry=telemetry,
                expected_field=expected_field,
            )
            request.state.intent = intent.value
            request.state.retrieval_count = telemetry.get("retrieval_count", 0)
            request.state.tool_outcome = telemetry.get("tool_outcome", "unknown")
            lead_data = extract_lead_fields(
                payload.message,
                lead_data,
                expected_field=expected_field,
            )
            lead_state = LeadState.from_dict(lead_state.to_dict())

            db.add(ChatMessage(session_id=session.id, role="user", content=payload.message, intent=intent.value))
            db.flush()
            if (
                lead_state.state in {"ready", "failed_retryable"}
                and not missing_required_fields(lead_data)
            ):
                validated_lead = LeadCapture(**lead_data)
                validated_data = validated_lead.model_dump(exclude_none=True)
                if not missing_required_fields(validated_data):
                    lead_data = validated_data
                    lead = update_lead(db, session, validated_lead)
                    notification = notify_lead(db, lead)
                    request.state.tool_outcome = (
                        "email_sent" if notification["status"] == "sent" else "email_failed"
                    )
                    if notification["status"] == "sent":
                        lead_state.state = "submitted"
                        reply = reply.rstrip() + (
                            " Your details have been sent to our team. "
                            "They will follow up with you soon."
                        )
                    else:
                        lead_state.state = "failed_retryable"
                        reply = (
                            "I couldn't send your details to the team just now. "
                            "Please email info@moinsystemsai.com and we'll follow up."
                        )
                else:
                    lead_state.state = "collecting"
            db.add(ChatMessage(session_id=session.id, role="assistant", content=reply, intent=intent.value))
            session.last_activity_at = datetime.now(timezone.utc)
            session.lead_state = lead_state.to_dict()
            session.lead_data = lead_data
            db.commit()

        return ChatMessageResponse(
            reply=reply,
            session_token=payload.session_token,
            intent=intent.value,
            lead_state=lead_state.to_dict(),
            request_id=request_id,
        )
    except HTTPException:
        request.state.tool_outcome = "failed"
        raise
    except LLMProviderError:
        request.state.tool_outcome = "failed"
        raise HTTPException(
            status_code=503,
            detail="The assistant is temporarily unavailable. Please try again.",
        )
    except Exception:
        request.state.tool_outcome = "failed"
        raise HTTPException(
            status_code=500,
            detail="Something went wrong while processing your message.",
        )
