from fastapi import FastAPI

from app.api.v1 import chat, health, leads, sessions
from app.core.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="MoinSystems AI Chatbot API",
        version="0.1.0",
        docs_url=None if settings.app_env == "production" else "/docs",
    )
    app.include_router(health.router, prefix="/api/v1")
    app.include_router(chat.router, prefix="/api/v1")
    app.include_router(sessions.router, prefix="/api/v1")
    app.include_router(leads.router, prefix="/api/v1")
    return app


app = create_app()