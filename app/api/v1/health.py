from datetime import datetime, timezone

from fastapi import APIRouter, Response, status

from app.core.config import get_settings
from app.db.session import check_database

router = APIRouter(tags=["health"])


@router.get("/health")
def health(response: Response) -> dict:
    settings = get_settings()
    db = check_database()
    ready = db["status"] == "ok"
    if not ready:
        # 503 tells Render's health check that this instance is not ready
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {
        "status": "ok" if ready else "degraded",
        "app": "moin-ai-chatbot",
        "environment": settings.app_env,
        "database": db,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }