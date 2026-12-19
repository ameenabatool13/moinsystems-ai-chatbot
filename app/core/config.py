from functools import lru_cache
from typing import Annotated, Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # App
    app_env: Literal["local", "staging", "production"] = "local"
    app_secret: str = "change-me"
    allowed_origins: Annotated[list[str], NoDecode] = []
    log_level: str = "INFO"

    # Database
    database_url: str

    # LLM / embeddings
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    llm_provider: Literal["openai", "anthropic", "fake"] = "openai"
    llm_timeout_seconds: float = 30.0
    llm_max_retries: int = 2
    llm_max_tokens: int = 800
    llm_temperature: float = 0.2
    conversation_history_messages: int = 6
    conversation_message_max_chars: int = 2000
    chat_message_max_chars: int = 2000
    session_ttl_hours: int = 24
    embedding_model: str = "text-embedding-3-small"
    embedding_dim: int = 1536
    embedding_provider: Literal["openai", "fake"] = "openai"
    retrieval_top_k: int = 5
    retrieval_min_score: float = 0.30
    # Email
    lead_email_to: str = "info@moinsystemsai.com"
    email_provider: Literal["smtp", "fake"] = "fake"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = "noreply@moinsystemsai.com"
    smtp_use_tls: bool = True
    smtp_timeout_seconds: float = 15.0
    email_max_retries: int = 2
    rate_limit_chat: str = "10/minute"
    rate_limit_lead: str = "5/minute"
    rate_limit_ip: str = "60/minute"
    max_request_body_bytes: int = 1_048_576
    admin_token: str = ""

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def split_origins(cls, v):
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    @field_validator("database_url")
    @classmethod
    def use_psycopg3_driver(cls, v: str) -> str:
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v[len(prefix):]
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()