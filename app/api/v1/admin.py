from fastapi import APIRouter, Depends

from app.core.security import require_admin_token

router = APIRouter(tags=["admin"], dependencies=[Depends(require_admin_token)])


@router.post("/admin/reindex")
def reindex():
    return {"status": "accepted", "message": "Reindex requested."}
