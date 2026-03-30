"""Payment router — Xendit paywall endpoints."""

import logging
import uuid

import base64
import io

import qrcode
import requests as http_client
from fastapi import APIRouter, Header, HTTPException, Request, status
from fastapi.responses import FileResponse

from ..appconfig import appconfig
from ..container import container
from ..database.models import DimensionTypes
from ..services.payment_xendit import payment_xendit_service

logger = logging.getLogger(__name__)

payment_router = APIRouter(prefix="/payment", tags=["payment"])

XENDIT_INVOICE_URL = "https://api.xendit.co/v2/invoices"
XENDIT_QRCODE_URL = "https://api.xendit.co/qr_codes"
XENDIT_QRCODE_GET_URL = "https://api.xendit.co/qr_codes/{qr_id}/payments"


# ---------------------------------------------------------------------------
# Per-photo payment (original)
# ---------------------------------------------------------------------------


@payment_router.post("/create/{mediaitem_id}")
def create_payment(mediaitem_id: uuid.UUID):
    """Create Xendit invoice for downloading a media item. Returns payment_url."""
    if not appconfig.xendit.enabled:
        raise HTTPException(status_code=403, detail="Paywall is not enabled.")

    try:
        container.mediacollection_service.get_item(mediaitem_id)
    except Exception as exc:
        raise HTTPException(status_code=404, detail=f"Media item {mediaitem_id} not found.") from exc

    if payment_xendit_service.is_paid(mediaitem_id):
        return {"status": "paid", "message": "Already paid. You can download now."}

    try:
        result = payment_xendit_service.create_invoice(mediaitem_id)
    except Exception as exc:
        logger.exception(exc)
        raise HTTPException(status_code=500, detail=f"Failed to create payment: {exc}") from exc

    return result


@payment_router.get("/status/{mediaitem_id}")
def get_payment_status(mediaitem_id: uuid.UUID):
    """Check payment status for a media item."""
    status_val = payment_xendit_service.get_payment_status(mediaitem_id)
    if status_val is None:
        return {"mediaitem_id": str(mediaitem_id), "status": "not_found"}
    return {"mediaitem_id": str(mediaitem_id), "status": status_val}


@payment_router.get("/download/{mediaitem_id}")
def download_media(mediaitem_id: uuid.UUID):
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


# ---------------------------------------------------------------------------
# Session payment (new)
# ---------------------------------------------------------------------------


@payment_router.post("/session/create")
def create_session_payment():
    """Create Xendit QRIS QR Code for session access. Returns session_payment_id and scannable QRIS image."""
    if not appconfig.xendit.enabled:
        raise HTTPException(status_code=403, detail="Paywall is not enabled.")
    if not appconfig.xendit.session_payment_enabled:
        raise HTTPException(status_code=403, detail="Session payment is not enabled.")

    cfg = appconfig.xendit
    if not cfg.secret_key:
        raise HTTPException(status_code=500, detail="Xendit secret_key is not configured.")

    reference_id = f"session-{uuid.uuid4()}"

    payload = {
        "reference_id": reference_id,
        "type": "DYNAMIC",
        "currency": "IDR",
        "amount": cfg.invoice_amount,
    }
    if cfg.qris_webhook_url:
        payload["callback_url"] = cfg.qris_webhook_url

    try:
        response = http_client.post(
            XENDIT_QRCODE_URL,
            json=payload,
            auth=(cfg.secret_key, ""),
            timeout=10,
            headers={"api-version": "2022-07-31"},
        )
        response.raise_for_status()
        data = response.json()
    except Exception as exc:
        logger.exception(exc)
        raise HTTPException(status_code=500, detail=f"Failed to create QRIS: {exc}") from exc

    qr_code_id = data["id"]
    qr_string = data.get("qr_string", "")

    from ..services.session_service import session_service

    # Use qr_code_id as xendit_id; no hosted payment URL for QRIS
    session_payment_id = session_service.create_session_payment(qr_code_id, "")
    logger.info(f"Created QRIS {qr_code_id} (reference {reference_id}), session_payment_id={session_payment_id}")

    # Encode actual QRIS string as scannable QR image
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=3)
    qr.add_data(qr_string)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    qr_data_url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()

    return {
        "session_payment_id": session_payment_id,
        "qr_image": qr_data_url,
        "amount": cfg.invoice_amount,
    }


@payment_router.get("/session/status/{session_payment_id}")
def get_session_payment_status(session_payment_id: str):
    """Check session payment status. If paid, returns token and remaining_seconds."""
    from ..services.session_service import session_service

    payment = session_service.get_session_payment(session_payment_id)
    if payment is None:
        raise HTTPException(status_code=404, detail="Session payment not found.")

    if not payment["paid"]:
        return {"status": "pending"}

    result = session_service.create_session_from_payment(session_payment_id)
    if result is None:
        return {"status": "pending"}

    token, remaining_seconds = result
    return {"status": "paid", "token": token, "remaining_seconds": remaining_seconds}


# ---------------------------------------------------------------------------
# Webhook (handles both per-photo and session payments)
# ---------------------------------------------------------------------------


@payment_router.post("/webhook")
async def xendit_webhook(request: Request, x_callback_token: str = Header(default="")):
    """Xendit webhook endpoint — called by Xendit when payment status changes."""
    payload = await request.json()

    # Verify token first
    cfg = appconfig.xendit
    if cfg.webhook_token and x_callback_token != cfg.webhook_token:
        logger.warning("Xendit webhook token mismatch — request rejected.")
        raise HTTPException(status_code=400, detail="Webhook token mismatch.")

    event = payload.get("event", "")

    # QRIS payment event: {"event": "qr.payment", "data": {"qr_id": "...", "status": "COMPLETED"}}
    if event == "qr.payment":
        qr_data = payload.get("data", {})
        qr_id = qr_data.get("qr_id", "")
        qr_status = qr_data.get("status", "").upper()
        if qr_status == "COMPLETED" and qr_id:
            from ..services.session_service import session_service

            session_service.mark_xendit_id_paid(qr_id)
            logger.info(f"QRIS payment completed for qr_id={qr_id}")
        return {"status": "ok"}

    # Invoice / media-item payment events
    external_id = payload.get("external_id", "")
    invoice_id = payload.get("id", "")
    status_str = payload.get("status", "").lower()

    if not invoice_id:
        raise HTTPException(status_code=400, detail="Missing invoice id.")

    # Legacy: session payments created via invoice (fallback)
    if external_id.startswith("session-"):
        if status_str in ("paid", "settled"):
            from ..services.session_service import session_service

            session_service.mark_xendit_id_paid(invoice_id)
        return {"status": "ok"}

    # Route media-item payments to payment_xendit_service
    success = payment_xendit_service.handle_webhook(payload, x_callback_token)
    if not success:
        raise HTTPException(status_code=400, detail="Webhook processing failed.")
    return {"status": "ok"}
