from fastapi import FastAPI

from app.api.v1 import admin, chat, health, leads, sessions
from app.core.config import get_settings
from app.core.logging import JsonRequestLogMiddleware
from fastapi.middleware.cors import CORSMiddleware
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from collections import defaultdict, deque
import time


class BodyLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        length = request.headers.get("content-length")
        limit = get_settings().max_request_body_bytes
        if length and int(length) > limit:
            return JSONResponse(status_code=413, content={"detail": "Request body too large."})
        return await call_next(request)


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        self.events = defaultdict(lambda: deque())

    async def dispatch(self, request: Request, call_next):
        if request.url.path not in {"/api/v1/chat/messages", "/api/v1/lead-capture", "/api/v1/sessions"}:
            return await call_next(request)
        key = f"{request.client.host if request.client else 'unknown'}:{request.url.path}"
        now = time.monotonic()
        window = self.events[key]
        while window and now - window[0] > 60:
            window.popleft()
        path = request.url.path
        limit = get_settings().rate_limit_chat if path.endswith("chat/messages") else get_settings().rate_limit_lead
        count = int(limit.split("/", 1)[0])
        if len(window) >= count:
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded."},
                headers={"Retry-After": "60"},
            )
        window.append(now)
        return await call_next(request)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="MoinSystems AI Chatbot API",
        version="0.1.0",
        docs_url=None if settings.app_env == "production" else "/docs",
    )
    origins = settings.allowed_origins
    if settings.app_env == "production" and "*" in origins:
        origins = []
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )
    app.add_middleware(JsonRequestLogMiddleware)
    app.add_middleware(BodyLimitMiddleware)
    app.add_middleware(RateLimitMiddleware)
    app.include_router(health.router, prefix="/api/v1")
    app.include_router(chat.router, prefix="/api/v1")
    app.include_router(sessions.router, prefix="/api/v1")
    app.include_router(leads.router, prefix="/api/v1")
    app.include_router(admin.router, prefix="/api/v1")
    return app


app = create_app()