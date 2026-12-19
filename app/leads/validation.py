import re

from email_validator import EmailNotValidError, validate_email
from pydantic import BaseModel, ConfigDict, Field, field_validator


def clean_text(value: str | None, max_chars: int) -> str | None:
    if value is None:
        return None
    value = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", value).strip()
    value = value[:max_chars].strip()
    return value or None


def normalize_email(value: str | None) -> str | None:
    if value is None:
        return None
    value = clean_text(value, 320)
    if not value:
        return None
    if value.lower() in {"test@test.com", "asdf", "n/a", "123456", "none", "null"}:
        raise ValueError("invalid email")
    try:
        return validate_email(value, check_deliverability=False).normalized
    except EmailNotValidError as exc:
        raise ValueError("invalid email") from exc


def normalize_phone(value: str | None) -> str | None:
    if value is None:
        return None
    value = clean_text(value, 50)
    if not value:
        return None
    if value.lower() in {"n/a", "123456", "none", "null"}:
        raise ValueError("invalid phone number")
    digits = re.sub(r"\D", "", value)
    if len(digits) < 7 or len(digits) > 15:
        raise ValueError("invalid phone number")
    if not re.fullmatch(r"[\d\s()+\-\.]+", value):
        raise ValueError("invalid phone number")
    return value


class LeadCapture(BaseModel):
    model_config = ConfigDict(extra="ignore")

    full_name: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=320)
    contact_number: str | None = Field(default=None, max_length=50)
    company_name: str | None = Field(default=None, max_length=200)
    project_summary: str | None = Field(default=None, max_length=4000)
    service_interest: list[str] | None = None
    timeline: str | None = Field(default=None, max_length=200)
    budget_range: str | None = Field(default=None, max_length=200)
    source_page: str | None = Field(default=None, max_length=2048)
    conversation_summary: str | None = Field(default=None, max_length=4000)

    @field_validator("full_name", "company_name", "timeline", "budget_range")
    @classmethod
    def clean_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = clean_text(value, 200)
        if value and value.lower() in {"n/a", "none", "null", "123456", "asdf"}:
            return None
        return value

    @field_validator("project_summary", "conversation_summary")
    @classmethod
    def clean_long_text(cls, value: str | None) -> str | None:
        return clean_text(value, 4000)

    @field_validator("email")
    @classmethod
    def clean_email(cls, value: str | None) -> str | None:
        return normalize_email(value)

    @field_validator("contact_number")
    @classmethod
    def clean_phone(cls, value: str | None) -> str | None:
        return normalize_phone(value)

    @field_validator("service_interest")
    @classmethod
    def clean_services(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        cleaned = []
        for item in value:
            item = clean_text(item, 100)
            if item and item not in cleaned:
                cleaned.append(item)
        return cleaned or None
