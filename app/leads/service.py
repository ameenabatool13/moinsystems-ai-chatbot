import re

from app.leads.validation import LeadCapture, normalize_email, normalize_phone
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ChatSession, LeadSubmission


PLACEHOLDERS = {"n/a", "none", "null", "asdf", "123456", "test"}


def extract_lead_fields(message: str, existing: dict | None = None) -> dict:
    data = dict(existing or {})
    text = re.sub(r"\s+", " ", message).strip()

    email_match = re.search(r"(?<![\w.-])[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+(?![\w.-])", text)
    if email_match:
        try:
            data["email"] = normalize_email(email_match.group(0))
        except ValueError:
            pass

    name_match = re.search(r"\b(?:my name is|i am|i'm)\s+([A-Za-z][A-Za-z .'-]{1,39})", text, re.I)
    if name_match:
        name = re.sub(r"\b(email|phone|number|contact)\b.*$", "", name_match.group(1), flags=re.I).strip(" ,")
        if name and name.lower() not in PLACEHOLDERS:
            data["full_name"] = name

    phone_match = re.search(r"(?:\+\d[\d\-\s().]{6,14}\d|\b\d{10,15}\b)", text)
    if phone_match:
        try:
            data["contact_number"] = normalize_phone(phone_match.group(0))
        except ValueError:
            pass

    company_match = re.search(r"\b(?:company|company name|organisation|organization)\s*(?:is|:)\s*([A-Za-z0-9][A-Za-z0-9 &.-]{1,99})", text, re.I)
    if company_match:
        data["company_name"] = company_match.group(1).strip()

    for field_name, pattern in (
        ("timeline", r"\b(?:timeline|start)\s*(?:is|:)?\s*([A-Za-z0-9][A-Za-z0-9 ,.-]{2,99})"),
        ("budget_range", r"\b(?:budget|budget range)\s*(?:is|:)?\s*([A-Za-z0-9][A-Za-z0-9 ,.$+-]{2,99})"),
    ):
        match = re.search(pattern, text, re.I)
        if match:
            data[field_name] = match.group(1).strip()

    return data


def missing_required_fields(data: dict | None) -> list[str]:
    data = data or {}
    return [name for name in ("full_name", "email", "contact_number") if not data.get(name)]


def update_lead(db: Session, session: ChatSession, payload: LeadCapture) -> LeadSubmission:
    lead = db.scalar(select(LeadSubmission).where(LeadSubmission.session_id == session.id))
    if lead is None:
        lead = LeadSubmission(session_id=session.id)
        db.add(lead)
    for field_name in payload.model_fields:
        value = getattr(payload, field_name)
        if value is not None:
            setattr(lead, field_name, value)
    db.commit()
    db.refresh(lead)
    return lead
