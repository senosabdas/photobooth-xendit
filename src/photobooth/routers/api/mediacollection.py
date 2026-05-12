import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Cookie, HTTPException, Query

from ...container import container
from ...database.schemas import MediaitemPublic
from ...services.session_service import session_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/mediacollection", tags=["mediacollection"])


@router.get("/", response_model=list[MediaitemPublic])
def api_getitems(
    offset: int = 0,
    limit: Annotated[int, Query(le=500)] = 500,
    session_token: str | None = None,
    pb_session: str | None = Cookie(default=None),
    admin: int = 0,
):
    """Gallery list. Admin (admin=1 query param) sees everything. Otherwise filter by session token
    from query param or pb_session cookie. If a session token is present but expired, return 401."""
    try:
        if admin == 1:
            return container.mediacollection_service.list_items(offset, limit)

        token = session_token or pb_session
        if token is not None:
            if not session_service.is_valid(token):
                raise HTTPException(status_code=401, detail="session expired or invalid")
            return container.mediacollection_service.list_items(offset, limit, session_token=token)
        return container.mediacollection_service.list_items(offset, limit)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(exc)
        raise HTTPException(status_code=500, detail=f"something went wrong, Exception: {exc}") from exc


@router.get("/{item_id}", response_model=MediaitemPublic)
def api_getitem(item_id: UUID):
    try:
        return container.mediacollection_service.get_item(item_id)
    except Exception as exc:
        logger.exception(exc)
        raise HTTPException(status_code=500, detail=f"something went wrong, Exception: {exc}") from exc


@router.delete("/{item_id}")
def api_gallery_delete(item_id: UUID):
    try:
        item = container.mediacollection_service.get_item(item_id, False)
        container.mediacollection_service.delete_item(item)
    except Exception as exc:
        logger.exception(exc)
        raise HTTPException(500, f"deleting failed: {exc}") from exc
    return {"ok": True}


@router.delete("/")
def api_gallery_delete_all():
    try:
        container.mediacollection_service.clear_all()
    except Exception as exc:
        logger.exception(exc)
        raise HTTPException(500, f"deleting all media items failed: {exc}") from exc

    return {"ok": True}
