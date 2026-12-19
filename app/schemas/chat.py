import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.core.config import get_settings


class ChatMessageRequest(BaseModel):
    session_token: str = Field(min_length=16, max_length=128)
    message: str = Field(min_length=1)
    source_page: str | None = Field(default=None, max_length=2048)

    @field_validator("session_token")
    @classmethod
    def validate_session_token(cls, value: str) -> str:
        value = value.strip()
        if not value or len(value) < 16:
            raise ValueError("invalid session token")
        return value

    @field_validator("message")
    @classmethod
    def validate_message(cls, value: str) -> str:
        value = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", value).strip()
        if not value:
            raise ValueError("message must not be empty")
        if len(value) > get_settings().chat_message_max_chars:
            raise ValueError("message is too long")
        return value


class ChatMessageResponse(BaseModel):
    reply: str
    session_token: str
    intent: Literal["normal_query", "service_inquiry", "pricing_quote", "high_buying_intent", "fallback"]
    lead_state: dict
    request_id: str
