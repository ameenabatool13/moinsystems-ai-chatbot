from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from app.chat.orchestrator import ChatOrchestrator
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
    try:
        reply, intent, lead_state = get_orchestrator().handle(payload.session_token, payload.message)
        return ChatMessageResponse(
            reply=reply,
            session_token=payload.session_token,
            intent=intent.value,
            lead_state=lead_state,
            request_id=request_id,
        )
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
