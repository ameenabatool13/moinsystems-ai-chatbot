import json
import logging
import time
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger("app.request")


class JsonLogFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        message = record.getMessage()
        try:
            payload = json.loads(message)
        except json.JSONDecodeError:
            payload = {"message": message}
        if not isinstance(payload, dict):
            payload = {"message": message}
        payload.setdefault("timestamp", datetime.now(timezone.utc).isoformat())
        payload["level"] = record.levelname
        payload["logger"] = record.name
        return json.dumps(payload, separators=(",", ":"), ensure_ascii=False)


class JsonRequestLogMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        request_id = str(uuid4())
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
                "path": request.url.path,
                "status": status_code,
                "latency_ms": round((time.perf_counter() - started) * 1000, 2),
                "intent": getattr(request.state, "intent", None),
                "retrieval_count": getattr(request.state, "retrieval_count", None),
                "tool_outcome": getattr(request.state, "tool_outcome", None),
            }
            logger.info(json.dumps(record, separators=(",", ":")))
