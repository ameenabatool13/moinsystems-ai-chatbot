import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.core.config import get_settings
from app.db.models import ChatSession
from app.db.session import get_engine
from app.schemas.lead import SessionCreateRequest, SessionCreateResponse
from sqlalchemy.orm import Session

router = APIRouter(tags=["sessions"])


class InvalidSessionError(Exception):
    pass


def load_active_session(db, token: str) -> ChatSession:
    session = db.scalar(select(ChatSession).where(ChatSession.session_token == token))
    if session is None or session.status != "active":
        raise InvalidSessionError("unknown session")
    ttl = get_settings().session_ttl_hours
    last = session.last_activity_at
    if last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) - last > timedelta(hours=ttl):
        raise InvalidSessionError("expired session")
    return session


@router.post("/sessions", response_model=SessionCreateResponse)
def create_session(payload: SessionCreateRequest):
    token = secrets.token_urlsafe(32)
    settings = get_settings()
    try:
        with Session(get_engine()) as db:
            session = ChatSession(
                session_token=token,
                source_page=payload.source_page,
                lead_state={"state": "idle", "collected_fields": [], "active": False, "missing_fields": ["full_name", "email", "contact_number"]},
                lead_data={},
            )
            db.add(session)
            db.commit()
    except Exception:
        raise HTTPException(status_code=503, detail="Session service is temporarily unavailable.")
    return SessionCreateResponse(session_token=token, expires_in_hours=settings.session_ttl_hours)
