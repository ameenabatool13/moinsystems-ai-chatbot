from fastapi import APIRouter, Depends, HTTPException

from app.core.security import require_admin_token

router = APIRouter(tags=["admin"], dependencies=[Depends(require_admin_token)])


@router.post("/admin/reindex")
def reindex():
    raise HTTPException(status_code=501, detail="Live reindex is not implemented.")
