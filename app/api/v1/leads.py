from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from app.api.v1.sessions import InvalidSessionError, load_active_session
from app.chat.state import LeadState
from app.db.session import get_engine
from app.leads.service import missing_required_fields, update_lead
from app.schemas.lead import LeadCaptureRequest, LeadCaptureResponse

router = APIRouter(tags=["leads"])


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
