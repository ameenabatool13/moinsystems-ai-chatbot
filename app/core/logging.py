import json
import logging
import re
import time
from uuid import uuid4

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware

_email = re.compile(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_phone = re.compile(r"(?<!\d)(?:\+?\d[\d\-\s().]{6,14}\d)(?!\d)")


def redact(value: object) -> str:
    text = str(value)
    text = _email.sub("[REDACTED_EMAIL]", text)
    text = _phone.sub("[REDACTED_PHONE]", text)
    return text


class JsonRequestLogMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        request_id = request.headers.get("x-request-id") or str(uuid4())
        request.state.request_id = request_id
        started = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            record = {
                "request_id": request_id,
                "method": request.method,
                "path": redact(request.url.path),
                "status": status_code,
                "latency_ms": round((time.perf_counter() - started) * 1000, 2),
                "intent": getattr(request.state, "intent", None),
                "retrieval_count": getattr(request.state, "retrieval_count", None),
                "tool_outcome": getattr(request.state, "tool_outcome", None),
                "error": redact(getattr(request.state, "error", None)) if getattr(request.state, "error", None) else None,
            }
            print(json.dumps(record, separators=(",", ":")))
