from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.sessions import InvalidSessionError, load_active_session
from app.chat.state import LeadState
from app.core.security import require_internal_token
from app.db.models import LeadSubmission
from app.db.session import get_engine
from app.leads.service import missing_required_fields, notify_lead, update_lead
from app.leads.validation import LeadCapture
from app.schemas.lead import LeadCaptureRequest, LeadCaptureResponse

router = APIRouter(tags=["leads"])


class LeadNotificationRequest(BaseModel):
    lead_id: UUID


@router.post("/lead-capture", response_model=LeadCaptureResponse)
def capture_lead(payload: LeadCaptureRequest, request: Request):
    request.state.intent = "lead_capture"
    request.state.retrieval_count = 0
    request.state.tool_outcome = "pending"
    try:
        with Session(get_engine()) as db:
            try:
                session = load_active_session(db, payload.session_token, for_update=True)
            except InvalidSessionError:
                raise HTTPException(status_code=401, detail="Unknown or expired session.")

            existing = dict(session.lead_data or {})
            updates = payload.model_dump(exclude={"session_token"}, exclude_none=True)
            existing.update(updates)
            existing = LeadCapture(**existing).model_dump(exclude_none=True)

            lead_state = LeadState.from_dict(session.lead_state)
            collected = set(lead_state.collected_fields)
            for field_name in ("full_name", "email", "contact_number"):
                if existing.get(field_name):
                    collected.add(field_name)
            lead_state.collected_fields = collected
            if lead_state.state != "submitted":
                lead_state.state = "ready" if len(collected) == 3 else "collecting"

            if lead_state.state != "submitted" and not missing_required_fields(existing):
                validated_lead = LeadCapture(**existing)
                lead = update_lead(db, session, validated_lead)
                notification = notify_lead(db, lead)
                if notification["status"] == "sent":
                    request.state.tool_outcome = "email_sent"
                    lead_state.state = "submitted"
                    message = (
                        "Your details have been sent to our team. "
                        "They will follow up with you soon."
                    )
                else:
                    request.state.tool_outcome = "email_failed"
                    lead_state.state = "failed_retryable"
                    message = (
                        "I couldn't send your details to the team just now. "
                        "Please email info@moinsystemsai.com and we'll follow up."
                    )
            else:
                request.state.tool_outcome = (
                    "already_submitted" if lead_state.state == "submitted" else "collecting"
                )
                message = None
            session.lead_data = existing
            session.lead_state = lead_state.to_dict()
            db.commit()
            missing = missing_required_fields(existing)
    except HTTPException:
        raise
    except Exception:
        request.state.tool_outcome = "failed"
        raise HTTPException(status_code=503, detail="Lead service is temporarily unavailable.")

    return LeadCaptureResponse(
        session_token=payload.session_token,
        lead_state=lead_state.to_dict(),
        missing_required_fields=missing,
        message=message,
    )


@router.post("/lead-notification", dependencies=[Depends(require_internal_token)])
def send_lead_notification(payload: LeadNotificationRequest, request: Request):
    request.state.intent = "lead_notification"
    request.state.retrieval_count = 0
    request.state.tool_outcome = "pending"
    try:
        with Session(get_engine()) as db:
            lead = db.scalar(
                select(LeadSubmission)
                .where(LeadSubmission.id == payload.lead_id)
                .with_for_update()
            )
            if lead is None:
                raise HTTPException(status_code=404, detail="Lead not found.")

            result = notify_lead(db, lead)
            db.commit()
            if result["status"] == "failed":
                request.state.tool_outcome = "email_failed"
                raise HTTPException(
                    status_code=502,
                    detail="Something went wrong. Please email info@moinsystemsai.com or try again.",
                )
            request.state.tool_outcome = "email_sent"
            return result
    except HTTPException:
        raise
    except Exception:
        request.state.tool_outcome = "failed"
        raise HTTPException(status_code=503, detail="Lead notification service is unavailable.")
