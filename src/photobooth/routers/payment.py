"""Payment router — Xendit paywall endpoints."""

import logging
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Request, status
from fastapi.responses import FileResponse

from ..appconfig import appconfig
from ..container import container
from ..database.models import DimensionTypes
from ..services.payment_xendit import payment_xendit_service

logger = logging.getLogger(__name__)

payment_router = APIRouter(prefix="/payment", tags=["payment"])


@payment_router.post("/create/{mediaitem_id}")
def create_payment(mediaitem_id: UUID):
    """Create Xendit invoice for downloading a media item. Returns payment_url."""
    if not appconfig.xendit.enabled:
        raise HTTPException(status_code=403, detail="Paywall is not enabled.")

    # verify media item exists
    try:
        container.mediacollection_service.get_item(mediaitem_id)
    except Exception as exc:
        raise HTTPException(status_code=404, detail=f"Media item {mediaitem_id} not found.") from exc

    # if already paid, no need to create new invoice
    if payment_xendit_service.is_paid(mediaitem_id):
        return {"status": "paid", "message": "Already paid. You can download now."}

    try:
        result = payment_xendit_service.create_invoice(mediaitem_id)
    except Exception as exc:
        logger.exception(exc)
        raise HTTPException(status_code=500, detail=f"Failed to create payment: {exc}") from exc

    return result


@payment_router.get("/status/{mediaitem_id}")
def get_payment_status(mediaitem_id: UUID):
    """Check payment status for a media item."""
    status_val = payment_xendit_service.get_payment_status(mediaitem_id)
    if status_val is None:
        return {"mediaitem_id": str(mediaitem_id), "status": "not_found"}
    return {"mediaitem_id": str(mediaitem_id), "status": status_val}


@payment_router.post("/webhook")
async def xendit_webhook(request: Request, x_callback_token: str = Header(default="")):
    """Xendit webhook endpoint — called by Xendit when payment status changes."""
    payload = await request.json()
    success = payment_xendit_service.handle_webhook(payload, x_callback_token)
    if not success:
        raise HTTPException(status_code=400, detail="Webhook processing failed.")
    return {"status": "ok"}


@payment_router.get("/download/{mediaitem_id}")
def download_media(mediaitem_id: UUID):
    """Download full-resolution media after payment is confirmed."""
    if appconfig.xendit.enabled and not payment_xendit_service.is_paid(mediaitem_id):
        status_val = payment_xendit_service.get_payment_status(mediaitem_id)
        if status_val is None:
            raise HTTPException(status_code=402, detail="Payment required. Use POST /payment/create/{mediaitem_id} to get payment link.")
        raise HTTPException(status_code=402, detail=f"Payment not completed. Current status: {status_val}")

    try:
        item = container.mediacollection_service.get_item(mediaitem_id)
        cached = container.mediacollection_service.cache.get_cached_repr(item, DimensionTypes.full, processed=True)
        return FileResponse(
            cached.filepath,
            status_code=status.HTTP_200_OK,
            headers={"Content-Disposition": f"attachment; filename={mediaitem_id}.jpg"},
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"Media item {mediaitem_id} not found.") from exc
    except Exception as exc:
        logger.exception(exc)
        raise HTTPException(status_code=500, detail=str(exc)) from exc
