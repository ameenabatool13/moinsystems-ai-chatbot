import json
import logging
import math
import sys
import time
from collections import defaultdict, deque

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.api.v1 import admin, chat, health, leads, sessions
from app.core.config import get_settings
from app.core.logging import JsonLogFormatter, JsonRequestLogMiddleware


class BodyLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        length = request.headers.get("content-length")
        limit = get_settings().max_request_body_bytes
        if length is not None:
            try:
                if not length.isascii() or not length.isdigit():
                    raise ValueError
                declared_length = int(length)
                if declared_length < 0:
                    raise ValueError
            except ValueError:
                return JSONResponse(
                    status_code=400,
                    content={"detail": "Malformed Content-Length header."},
                )
            if declared_length > limit:
                return JSONResponse(status_code=413, content={"detail": "Request body too large."})

        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > limit:
                return JSONResponse(status_code=413, content={"detail": "Request body too large."})
            body.extend(chunk)

        request_body = bytes(body)
        received = False

        async def replay_body():
            nonlocal received
            if received:
                return {"type": "http.disconnect"}
            received = True
            return {"type": "http.request", "body": request_body, "more_body": False}

        request._body = request_body
        request._receive = replay_body
        return await call_next(request)


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        self.events = defaultdict(deque)
        self.periods = {}

    @staticmethod
    def _parse_limit(value: str) -> tuple[int, int]:
        count_text, unit = value.split("/", 1)
        seconds = {
            "second": 1,
            "minute": 60,
            "hour": 3600,
        }.get(unit.lower().rstrip("s"))
        count = int(count_text)
        if count < 1 or seconds is None:
            raise ValueError("Invalid rate limit setting.")
        return count, seconds

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if path not in {"/api/v1/chat/messages", "/api/v1/lead-capture", "/api/v1/sessions"}:
            return await call_next(request)

        settings = get_settings()
        remote_ip = request.client.host if request.client else "unknown"
        if settings.trusted_proxy:
            forwarded_for = request.headers.get("x-forwarded-for", "")
            if forwarded_for.strip():
                remote_ip = forwarded_for.rsplit(",", 1)[-1].strip()

        body = await request.body()
        received = False

        async def replay_rate_body():
            nonlocal received
            if received:
                return {"type": "http.disconnect"}
            received = True
            return {"type": "http.request", "body": body, "more_body": False}

        request._receive = replay_rate_body
        try:
            data = json.loads(body) if body else {}
        except (json.JSONDecodeError, UnicodeDecodeError):
            data = {}

        now = time.monotonic()
        for key in list(self.events):
            events = self.events[key]
            period = self.periods.get(key, 3600)
            while events and now - events[0] >= period:
                events.popleft()
            if not events:
                del self.events[key]
                self.periods.pop(key, None)

        buckets = [(f"ip:{remote_ip}", settings.rate_limit_ip)]
        if path == "/api/v1/chat/messages":
            session_limit = settings.rate_limit_chat
        elif path == "/api/v1/lead-capture":
            session_limit = settings.rate_limit_lead
        else:
            session_limit = None

        if session_limit:
            token = data.get("session_token") if isinstance(data, dict) else None
            session_key = f"session:{path}:{token}" if token else f"session-ip:{path}:{remote_ip}"
            buckets.append((session_key, session_limit))

        parsed = [(key, *self._parse_limit(limit)) for key, limit in buckets]
        for key, count, period in parsed:
            self.periods[key] = period
            events = self.events[key]
            while events and now - events[0] >= period:
                events.popleft()
            if len(events) >= count:
                retry_after = max(1, math.ceil(period - (now - events[0])))
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Rate limit exceeded."},
                    headers={"Retry-After": str(retry_after)},
                )

        for key, _, _ in parsed:
            self.events[key].append(now)
        return await call_next(request)


def create_app():
    settings = get_settings()
    app = FastAPI(
        title="MoinSystems AI Chatbot API",
        version="0.1.0",
        docs_url=None if settings.app_env == "production" else "/docs",
    )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        detail = [
            {
                "loc": list(error.get("loc", [])),
                "msg": str(error.get("msg", "Invalid request.")),
            }
            for error in exc.errors()
        ]
        return JSONResponse(status_code=422, content={"detail": detail})

    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(JsonRequestLogMiddleware)
    app.add_middleware(BodyLimitMiddleware)
    app.include_router(health.router, prefix="/api/v1")
    app.include_router(chat.router, prefix="/api/v1")
    app.include_router(sessions.router, prefix="/api/v1")
    app.include_router(leads.router, prefix="/api/v1")
    app.include_router(admin.router, prefix="/api/v1")

    origins = settings.allowed_origins
    if settings.app_env == "production" and "*" in origins:
        origins = []
    return CORSMiddleware(
        app=app,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
                expose_headers=["Retry-After", "X-Request-ID"],

    )


def configure_logging(log_level: str) -> None:
    level = logging.getLevelName(log_level.upper())
    if not isinstance(level, int):
        raise ValueError(f"Invalid LOG_LEVEL: {log_level}")
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonLogFormatter())
    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(level)


configure_logging(get_settings().log_level)
app = create_app()
