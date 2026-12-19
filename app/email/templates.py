import html
import re
from datetime import datetime, timezone


def _safe(value, max_chars: int = 4000) -> str:
    if value is None:
        return ""
    text = re.sub(r"[\r\n\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", str(value))
    text = re.sub(r"(?i)\b(?:bcc|cc|to|from):[^,;\n]*", "", text)
    return html.escape(text[:max_chars].strip())


def sanitize_header(value: str, max_chars: int = 300) -> str:
    return re.sub(r"[\r\n]", "", str(value))[:max_chars].strip()


def render_notification(payload: dict) -> tuple[str, str, str]:
    name = _safe(payload.get("full_name"))
    email = _safe(payload.get("email"))
    phone = _safe(payload.get("contact_number"))
    company = _safe(payload.get("company_name") or "Not provided")
    question = _safe(payload.get("visitor_question") or "Not provided")
    service = _safe(payload.get("service_interest") or "Not provided")
    project = _safe(payload.get("project_summary") or "Not provided")
    timeline = _safe(payload.get("timeline") or "Not provided")
    budget = _safe(payload.get("budget_range") or "Not provided")
    source = _safe(payload.get("source_page") or "Not provided")
    summary = _safe(payload.get("conversation_summary") or "Not provided")
    timestamp = payload.get("timestamp") or datetime.now(timezone.utc).isoformat()

    subject = sanitize_header(f"Website lead follow-up: {name or 'Visitor'}")
    text = (
        f"Name: {html.unescape(name)}\nEmail: {html.unescape(email)}\n"
        f"Contact number: {html.unescape(phone)}\nCompany: {html.unescape(company)}\n"
        f"Visitor question: {html.unescape(question)}\nService interest: {html.unescape(service)}\n"
        f"Project summary: {html.unescape(project)}\nTimeline: {html.unescape(timeline)}\n"
        f"Budget: {html.unescape(budget)}\nSource page: {html.unescape(source)}\n"
        f"Conversation summary: {html.unescape(summary)}\nTimestamp: {timestamp}\n"
    )
    html_body = (
        "<h2>Website lead follow-up</h2>"
        "<table>"
        f"<tr><td>Name</td><td>{name}</td></tr>"
        f"<tr><td>Email</td><td>{email}</td></tr>"
        f"<tr><td>Contact number</td><td>{phone}</td></tr>"
        f"<tr><td>Company</td><td>{company}</td></tr>"
        f"<tr><td>Visitor question</td><td>{question}</td></tr>"
        f"<tr><td>Service interest</td><td>{service}</td></tr>"
        f"<tr><td>Project summary</td><td>{project}</td></tr>"
        f"<tr><td>Timeline</td><td>{timeline}</td></tr>"
        f"<tr><td>Budget</td><td>{budget}</td></tr>"
        f"<tr><td>Source page</td><td>{source}</td></tr>"
        f"<tr><td>Conversation summary</td><td>{summary}</td></tr>"
        f"<tr><td>Timestamp</td><td>{_safe(timestamp)}</td></tr>"
        "</table>"
    )
    return subject, text, html_body
