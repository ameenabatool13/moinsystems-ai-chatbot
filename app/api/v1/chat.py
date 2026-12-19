from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from app.chat.orchestrator import ChatOrchestrator
from app.llm.base import LLMProviderError
from app.llm.factory import get_llm_provider
from app.schemas.chat import ChatMessageRequest, ChatMessageResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.sessions import InvalidSessionError, load_active_session
from app.chat.state import LeadState
from app.db.models import ChatMessage
from app.db.session import get_engine
from app.leads.service import extract_lead_fields
from app.core.config import get_settings
from datetime import datetime, timezone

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
    try:
        with Session(get_engine()) as db:
            try:
                session = load_active_session(db, payload.session_token)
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

            reply, intent, lead_state_data = get_orchestrator().handle(
                payload.session_token,
                payload.message,
                history=history,
                lead_state=lead_state,
                lead_data=lead_data,
            )
            lead_data = extract_lead_fields(payload.message, lead_data)
            lead_state = LeadState.from_dict(lead_state.to_dict())

            db.add(ChatMessage(session_id=session.id, role="user", content=payload.message, intent=intent.value))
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
        raise
    except LLMProviderError:
        raise HTTPException(
            status_code=503,
            detail="The assistant is temporarily unavailable. Please try again.",
        )
    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Something went wrong while processing your message.",
        )
