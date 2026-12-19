from pydantic import BaseModel, Field

from app.leads.validation import LeadCapture


class SessionCreateRequest(BaseModel):
    source_page: str | None = Field(default=None, max_length=2048)


class SessionCreateResponse(BaseModel):
    session_token: str
    expires_in_hours: int


class LeadCaptureRequest(LeadCapture):
    session_token: str = Field(min_length=16, max_length=128)


class LeadCaptureResponse(BaseModel):
    session_token: str
    lead_state: dict
    missing_required_fields: list[str]
    message: str | None = None
