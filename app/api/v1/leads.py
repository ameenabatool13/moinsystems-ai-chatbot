from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from app.api.v1.sessions import InvalidSessionError, load_active_session
from app.chat.state import LeadState
from app.db.session import get_engine
from app.leads.service import missing_required_fields, update_lead
from app.schemas.lead import LeadCaptureRequest, LeadCaptureResponse
from datetime import datetime, timezone
from uuid import UUID
from fastapi import Depends
from pydantic import BaseModel
from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import require_internal_token
from app.db.models import ChatMessage, EmailNotification, LeadSubmission
from app.email.service import EmailProviderError, get_email_provider, send_with_retry
from app.email.templates import render_notification

router = APIRouter(tags=["leads"])


class LeadNotificationRequest(BaseModel):
    lead_id: UUID


@router.post("/lead-capture", response_model=LeadCaptureResponse)
def capture_lead(payload: LeadCaptureRequest):
    try:
        with Session(get_engine()) as db:
            try:
                session = load_active_session(db, payload.session_token)
            except InvalidSessionError:
                raise HTTPException(status_code=401, detail="Unknown or expired session.")

            existing = dict(session.lead_data or {})
            updates = payload.model_dump(exclude={"session_token"}, exclude_none=True)
            existing.update(updates)

            lead_state = LeadState.from_dict(session.lead_state)
            collected = set(lead_state.collected_fields)
            for field_name in ("full_name", "email", "contact_number"):
                if existing.get(field_name):
                    collected.add(field_name)
            lead_state.collected_fields = collected
            lead_state.state = "ready" if len(collected) == 3 else "collecting"

            update_lead(db, session, payload)
            session.lead_data = existing
            session.lead_state = lead_state.to_dict()
            db.commit()
            missing = missing_required_fields(existing)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=503, detail="Lead service is temporarily unavailable.")

    return LeadCaptureResponse(
        session_token=payload.session_token,
        lead_state=lead_state.to_dict(),
        missing_required_fields=missing,
    )


@router.post("/lead-notification", dependencies=[Depends(require_internal_token)])
def send_lead_notification(payload: LeadNotificationRequest):
    try:
        with Session(get_engine()) as db:
            lead = db.scalar(select(LeadSubmission).where(LeadSubmission.id == payload.lead_id))
            if lead is None:
                raise HTTPException(status_code=404, detail="Lead not found.")

            sent = db.scalar(
                select(EmailNotification).where(
                    EmailNotification.lead_id == lead.id,
                    EmailNotification.status == "sent",
                )
            )
            if sent:
                return {
                    "status": "sent",
                    "provider_message_id": sent.provider_message_id,
                    "repeat": True,
                }

            messages = db.scalars(
                select(ChatMessage)
                .where(ChatMessage.session_id == lead.session_id)
                .order_by(ChatMessage.created_at.desc())
                .limit(6)
            ).all()
            visitor_question = next(
                (m.content for m in reversed(messages) if m.role == "user"),
                "Not provided",
            )
            conversation_summary = " | ".join(
                f"{m.role}: {m.content[:300]}" for m in reversed(messages)
            )
            payload_data = {
                "full_name": lead.full_name,
                "email": lead.email,
                "contact_number": lead.contact_number,
                "company_name": lead.company_name,
                "visitor_question": visitor_question,
                "service_interest": ", ".join(lead.service_interest or []),
                "project_summary": lead.project_summary,
                "timeline": lead.timeline,
                "budget_range": lead.budget_range,
                "source_page": lead.source_page,
                "conversation_summary": lead.conversation_summary or conversation_summary,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            subject, text, html = render_notification(payload_data)
            recipient = get_settings().lead_email_to
            notification = EmailNotification(
                lead_id=lead.id,
                recipient=recipient,
                subject=subject,
                status="pending",
                attempts=0,
            )
            db.add(notification)
            db.flush()

            try:
                provider_message_id = send_with_retry(
                    get_email_provider(), recipient, subject, text, html
                )
                notification.status = "sent"
                notification.attempts = getattr(notification, "attempts", 0) + 1
                notification.provider_message_id = provider_message_id
                notification.sent_at = datetime.now(timezone.utc)
                notification.error_message = None
                db.commit()
                return {"status": "sent", "provider_message_id": provider_message_id, "repeat": False}
            except EmailProviderError as exc:
                notification.status = "failed"
                notification.attempts = getattr(notification, "attempts", 0) + 1
                notification.error_message = "Delivery failed due to a provider or connection error."
                db.commit()
                raise HTTPException(
                    status_code=502,
                    detail="Something went wrong. Please email info@moinsystemsai.com or try again.",
                )
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=503, detail="Lead notification service is unavailable.")
