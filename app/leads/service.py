import re
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import ChatMessage, ChatSession, EmailNotification, LeadSubmission
from app.email.service import EmailProviderError, get_email_provider, send_with_retry
from app.email.templates import render_notification
from app.leads.validation import LeadCapture, normalize_email, normalize_phone

PLACEHOLDERS = {"n/a", "none", "null", "asdf", "123456", "test"}


def extract_lead_fields(
    message: str,
    existing: dict | None = None,
    *,
    expected_field: str | None = None,
) -> dict:
    data = dict(existing or {})
    text = re.sub(r"\s+", " ", message).strip()

    email_match = re.search(r"(?<![\w.-])[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+(?![\w.-])", text)
    if email_match:
        try:
            data["email"] = normalize_email(email_match.group(0))
        except ValueError:
            pass

    excluded_name_starts = (
        r"interested|looking|not|trying|ready|wondering|hi|hello|yes|no|"
        r"a|an|the|from|in|here"
    )
    name_prefix = re.match(r"(?i)^my name is\s+(.+)$", text)
    if name_prefix is None and expected_field == "full_name":
        name_prefix = re.match(r"(?i)^(?:i\s+am|i['’]?m)\s+(.+)$", text)
    name = None
    if name_prefix:
        candidate = re.match(
            r"[A-Za-z][A-Za-z'-]*(?:\s+[A-Za-z][A-Za-z'-]*)*",
            name_prefix.group(1),
        )
        if candidate:
            words = candidate.group(0).split()
            stop_words = {"and", "my", "email", "phone", "number"}
            words = words[: next(
                (index for index, word in enumerate(words) if word.lower() in stop_words),
                len(words),
            )]
            if words and len(words) <= 4:
                # Do not absorb lowercase trailing prose after an already capitalized name.
                if words[0][0].isupper():
                    words = words[: next(
                        (index for index, word in enumerate(words[1:], 1) if word[0].islower()),
                        len(words),
                    )]
                name = " ".join(words)
    is_question = "?" in text or re.match(
        r"(?i)^(?:do|does|did|can|could|would|will|what|when|where|why|who|"
        r"how|is|are|am|have|has|should|may)\b",
        text,
    )
    if (
        name is None
        and not name_prefix
        and expected_field == "full_name"
        and not is_question
    ):
        candidate = re.fullmatch(
            r"[A-Za-z][A-Za-z'-]*(?:[ ]+[A-Za-z][A-Za-z'-]*){0,3}",
            text,
        )
        if candidate:
            name = candidate.group(0)

    if name and name.lower() not in PLACEHOLDERS and not re.match(
        rf"(?i)^(?:{excluded_name_starts})\b",
        name,
    ):
        data["full_name"] = name.title()

    for phone_match in re.finditer(
        r"(?<![\w+])\+?\(?\d(?:[\d\s().-]*\d)?(?!\w)",
        text,
    ):
        formatted_phone = phone_match.group(0).strip()
        compact_phone = re.sub(r"[\s().-]", "", formatted_phone)
        if not re.fullmatch(r"\+?\d{10,15}", compact_phone):
            continue
        try:
            data["contact_number"] = normalize_phone(formatted_phone)
            break
        except ValueError:
            pass

    company_match = re.search(r"\b(?:company|company name|organisation|organization)\s*(?:is|:)\s*([A-Za-z0-9][A-Za-z0-9 &.-]{1,99})", text, re.I)
    if company_match:
        data["company_name"] = company_match.group(1).strip()

    timeline_match = re.search(
        r"\btimeline\s*(?:is|:)\s*([^;?.]{2,100})",
        text,
        re.I,
    )
    if timeline_match:
        data["timeline"] = timeline_match.group(1).strip()
    else:
        timeline_match = re.search(
            r"\b(within|in)\s+(\d{1,3}\s+(?:weeks?|months?))\b",
            text,
            re.I,
        )
        if timeline_match:
            data["timeline"] = f"{timeline_match.group(1)} {timeline_match.group(2)}"

    budget_match = re.search(
        r"\bbudget\s*(?:is|:)\s*([^;?.]{2,100})",
        text,
        re.I,
    )
    if budget_match:
        data["budget_range"] = budget_match.group(1).strip()
    else:
        budget_match = re.search(
            r"\b\d[\d,]*(?:\.\d+)?\s*[-–]\s*\d[\d,]*(?:\.\d+)?\s*"
            r"(?:dollars?|usd|pkr)\b",
            text,
            re.I,
        )
        if budget_match:
            data["budget_range"] = budget_match.group(0).strip()

    return data


def missing_required_fields(data: dict | None) -> list[str]:
    data = data or {}
    return [name for name in ("full_name", "email", "contact_number") if not data.get(name)]


def update_lead(db: Session, session: ChatSession, payload: LeadCapture | dict) -> LeadSubmission:
    values = payload.model_dump(exclude_none=True) if isinstance(payload, LeadCapture) else payload
    lead = db.scalar(
        select(LeadSubmission)
        .where(LeadSubmission.session_id == session.id)
        .with_for_update()
    )
    if lead is None:
        lead = LeadSubmission(session_id=session.id)
        db.add(lead)
    for field_name, value in values.items():
        if field_name in LeadCapture.model_fields and value is not None:
            setattr(lead, field_name, value)
    db.flush()
    return lead


def notify_lead(db: Session, lead: LeadSubmission) -> dict:
    sent = db.scalar(
        select(EmailNotification)
        .where(
            EmailNotification.lead_id == lead.id,
            EmailNotification.status == "sent",
        )
        .with_for_update()
    )
    if sent:
        return {
            "status": "sent",
            "provider_message_id": sent.provider_message_id,
            "repeat": True,
        }

    notification = db.scalar(
        select(EmailNotification)
        .where(
            EmailNotification.lead_id == lead.id,
            EmailNotification.status != "sent",
        )
        .order_by(EmailNotification.created_at.desc())
        .limit(1)
        .with_for_update()
    )
    messages = db.scalars(
        select(ChatMessage)
        .where(ChatMessage.session_id == lead.session_id)
        .order_by(ChatMessage.created_at.desc())
        .limit(6)
    ).all()
    conversation = list(reversed(messages))
    visitor_question = next(
        (message.content for message in reversed(conversation) if message.role == "user"),
        "Not provided",
    )
    conversation_summary = " | ".join(
        f"{message.role}: {message.content[:300]}" for message in conversation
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
    }
    subject, text, html = render_notification(payload_data)
    recipient = get_settings().lead_email_to
    if notification is None:
        notification = EmailNotification(
            lead_id=lead.id,
            recipient=recipient,
            subject=subject,
            status="pending",
            attempts=0,
        )
        db.add(notification)
    else:
        notification.recipient = recipient
        notification.subject = subject
        notification.status = "pending"
        notification.error_message = None
    db.flush()

    try:
        provider_message_id, send_attempts = send_with_retry(
            get_email_provider(),
            recipient,
            subject,
            text,
            html,
            return_attempts=True,
        )
    except EmailProviderError as exc:
        notification.status = "failed"
        notification.attempts = (notification.attempts or 0) + getattr(exc, "attempts", 1)
        notification.error_message = "Delivery failed due to a provider or connection error."
        db.flush()
        return {"status": "failed", "provider_message_id": None, "repeat": False}

    notification.status = "sent"
    notification.attempts = (notification.attempts or 0) + send_attempts
    notification.provider_message_id = provider_message_id
    notification.sent_at = datetime.now(timezone.utc)
    notification.error_message = None
    db.flush()
    return {"status": "sent", "provider_message_id": provider_message_id, "repeat": False}
