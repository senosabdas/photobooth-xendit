"""R2 cloud upload API endpoints."""

import io
import uuid

import qrcode
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from ...container import container
from ...services.sse import sse_service
from ...services.sse.sse_ import SseEventQrTrigger

r2_router = APIRouter(prefix="/api/r2", tags=["r2"])


@r2_router.get("/status")
def get_r2_status():
    """Return whether the R2 upload service is active."""
    return {"enabled": container.r2_upload_service.is_running()}


@r2_router.get("/pending-qr")
def get_pending_qr():
    """Return the most recent QR trigger (used by frontend polling)."""
    return container.r2_upload_service.get_pending_qr()


@r2_router.get("/{mediaitem_id}")
def get_upload_status(mediaitem_id: uuid.UUID):
    """Return R2 upload status and public URL for a media item."""
    record = container.r2_upload_service.get_upload_record(mediaitem_id)
    if record is None:
        raise HTTPException(status_code=404, detail="No upload record found for this media item.")
    return {
        "mediaitem_id": str(mediaitem_id),
        "status": record.status,
        "public_url": record.public_url,
        "r2_key": record.r2_key,
        "created_at": record.created_at.isoformat() if record.created_at else None,
        "updated_at": record.updated_at.isoformat() if record.updated_at else None,
    }


@r2_router.get("/{mediaitem_id}/qr.png")
def get_upload_qr(mediaitem_id: uuid.UUID):
    """Return a PNG QR code image for the media item's public download URL."""
    record = container.r2_upload_service.get_upload_record(mediaitem_id)
    if record is None or record.status != "done" or not record.public_url:
        raise HTTPException(status_code=404, detail="Download URL not available yet.")

    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=2)
    qr.add_data(record.public_url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return Response(content=buf.getvalue(), media_type="image/png")


@r2_router.post("/{mediaitem_id}/trigger-qr")
def trigger_qr_display(mediaitem_id: uuid.UUID):
    """Emit SSE event to show QR modal for this media item on the photobooth screen."""
    container.r2_upload_service.set_qr_trigger(str(mediaitem_id))
    sse_service.dispatch_event(SseEventQrTrigger(mediaitem_id=str(mediaitem_id)))
    return {"triggered": True, "mediaitem_id": str(mediaitem_id)}


@r2_router.post("/{mediaitem_id}/upload")
def trigger_upload(mediaitem_id: uuid.UUID):
    """Manually trigger R2 upload for a media item (e.g. retry after failure)."""
    if not container.r2_upload_service.is_running():
        raise HTTPException(status_code=503, detail="R2 upload service is not running. Check r2 config.")
    container.r2_upload_service.enqueue_upload(mediaitem_id)
    return {"queued": True, "mediaitem_id": str(mediaitem_id)}
