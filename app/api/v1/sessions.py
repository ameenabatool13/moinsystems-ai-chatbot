import secrets
import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import ChatSession
from app.db.session import get_engine
from app.schemas.lead import SessionCreateRequest, SessionCreateResponse

router = APIRouter(tags=["sessions"])
logger = logging.getLogger(__name__)


class InvalidSessionError(Exception):
    pass


def load_active_session(db, token: str, *, for_update: bool = False) -> ChatSession:
    statement = select(ChatSession).where(ChatSession.session_token == token)
    if for_update:
        statement = statement.with_for_update()
    session = db.scalar(statement)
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
    except Exception as exc:
        logger.error("session creation failed exception_type=%s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="Session service is temporarily unavailable.")
    return SessionCreateResponse(session_token=token, expires_in_hours=settings.session_ttl_hours)
