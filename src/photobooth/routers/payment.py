"""Payment router — Xendit paywall endpoints."""

import base64
import io
import logging
import uuid
from threading import Lock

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
    if appconfig.xendit.enabled:
        status_val = payment_xendit_service.get_payment_status(mediaitem_id)
        if status_val is None:
            raise HTTPException(status_code=402, detail="Payment required. Use POST /payment/create/{mediaitem_id} to get payment link.")
        if status_val != "paid":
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
def create_session_payment(feature_id: str = "", quantity: int = 1, voucher_code: str = ""):
    """Create Xendit QRIS QR Code for session access. Returns session_payment_id and scannable QRIS image.
    quantity: number of duration units to purchase (used when feature has duration_unit_minutes > 0)."""
    if not appconfig.xendit.enabled:
        raise HTTPException(status_code=403, detail="Paywall is not enabled.")
    if not appconfig.xendit.session_payment_enabled:
        raise HTTPException(status_code=403, detail="Session payment is not enabled.")

    cfg = appconfig.xendit
    if not cfg.secret_key:
        raise HTTPException(status_code=500, detail="Xendit secret_key is not configured.")

    quantity = max(1, min(quantity, 60))  # clamp 1–60 units

    # Resolve amount and duration from selected feature, or fall back to defaults
    amount = cfg.invoice_amount
    feature_name = ""
    feature_duration_minutes = 0

    if feature_id and cfg.features:
        matched = next((f for f in cfg.features if f.id == feature_id), None)
        if matched:
            feature_name = matched.name
            if matched.duration_unit_minutes > 0:
                # Per-unit pricing on feature: multiply by quantity
                amount = matched.price * quantity
                feature_duration_minutes = matched.duration_unit_minutes * quantity
            else:
                amount = matched.price
                feature_duration_minutes = matched.duration_minutes or 0
    elif cfg.payment_unit_minutes > 0 and cfg.payment_unit_price > 0:
        # Global per-time-unit pricing (no specific feature selected)
        amount = cfg.payment_unit_price * quantity
        feature_duration_minutes = cfg.payment_unit_minutes * quantity

    # Apply voucher discount before creating QRIS
    applied_voucher = None
    discount_value = 0
    if voucher_code:
        from ..services.voucher_service import voucher_service

        v_result = voucher_service.validate(voucher_code, amount)
        if not v_result["valid"]:
            raise HTTPException(status_code=400, detail=v_result["message"])
        discount_value = v_result["discount_value"]
        amount = v_result["final_amount"]
        applied_voucher = voucher_code.strip().upper()

    reference_id = f"session-{uuid.uuid4()}"

    payload = {
        "reference_id": reference_id,
        "type": "DYNAMIC",
        "currency": "IDR",
        "amount": max(amount, 1),  # Xendit requires amount >= 1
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
    session_payment_id = session_service.create_session_payment(
        qr_code_id, "", duration_minutes=feature_duration_minutes, voucher_code=applied_voucher
    )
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
        "amount": amount,
        "feature_name": feature_name,
        "discount_value": discount_value,
        "voucher_code": applied_voucher,
    }


@payment_router.get("/session/status/{session_payment_id}")
def get_session_payment_status(session_payment_id: str):
    """Check session payment status. If paid, returns token and remaining_seconds."""
    from ..services.session_service import session_service

    payment = session_service.get_session_payment(session_payment_id)
    if payment is None:
        raise HTTPException(status_code=404, detail="Session payment not found.")

    # If not yet marked paid by webhook, poll Xendit directly as fallback
    if not payment["paid"]:
        qr_id = payment.get("xendit_id", "")
        if qr_id:
            try:
                cfg = appconfig.xendit
                resp = http_client.get(
                    XENDIT_QRCODE_GET_URL.format(qr_id=qr_id),
                    auth=(cfg.secret_key, ""),
                    timeout=5,
                    headers={"api-version": "2022-07-31"},
                )
                logger.debug("Xendit poll status=%s", resp.status_code)
                if resp.status_code == 200:
                    xendit_data = resp.json()
                    payments_list = xendit_data.get("data", [])
                    for p in payments_list:
                        if p.get("status", "").upper() in ("COMPLETED", "SUCCEEDED"):
                            session_service.mark_xendit_id_paid(qr_id)
                            logger.info(f"Fallback poll: marked qr_id={qr_id} as paid")
                            break
            except Exception as exc:
                logger.warning(f"Fallback Xendit poll failed for qr_id={qr_id}: {exc}")

    if not payment["paid"]:
        return {"status": "pending"}

    result = session_service.create_session_from_payment(session_payment_id)
    if result is None:
        raise HTTPException(status_code=410, detail="Session has expired or ended.")

    token, remaining_seconds = result
    return {"status": "paid", "token": token, "remaining_seconds": remaining_seconds}


# ---------------------------------------------------------------------------
# Print payment (pay-per-print QRIS)
# ---------------------------------------------------------------------------

# in-memory store: payment_id -> {xendit_id, mediaitem_id, quantity, total, paid}
_print_payments: dict[str, dict] = {}
_print_lock = Lock()
PRINT_COPIES_ACTION = 1


def _print_item(mediaitem_id: uuid.UUID):
    actions = appconfig.share.actions
    if not appconfig.share.sharing_enabled or len(actions) <= PRINT_COPIES_ACTION:
        raise HTTPException(status_code=503, detail="Layanan cetak belum aktif.")
    action = actions[PRINT_COPIES_ACTION].processing
    if action.share_type != "command" or "{copies}" not in action.share_command:
        raise HTTPException(status_code=503, detail="Konfigurasi jumlah salinan belum tersedia.")
    try:
        return container.mediacollection_service.get_item(mediaitem_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Foto tidak ditemukan.") from exc


@payment_router.post("/print/create")
def create_print_payment(mediaitem_id: uuid.UUID, quantity: int):
    """Create QRIS payment for printing. Returns payment_id and QR image."""
    cfg = appconfig.xendit
    if not cfg.enabled or not cfg.print_payment_enabled:
        raise HTTPException(status_code=403, detail="Print payment not enabled.")
    if not cfg.secret_key:
        raise HTTPException(status_code=500, detail="Xendit secret_key is not configured.")
    if quantity < 1 or quantity > 99:
        raise HTTPException(status_code=400, detail="Quantity must be between 1 and 99.")

    _print_item(mediaitem_id)
    total = quantity * cfg.print_price_per_copy
    reference_id = f"print-{uuid.uuid4()}"

    payload = {
        "reference_id": reference_id,
        "type": "DYNAMIC",
        "currency": "IDR",
        "amount": total,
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

    payment_id = str(uuid.uuid4())
    with _print_lock:
        _print_payments[payment_id] = {
            "xendit_id": qr_code_id,
            "mediaitem_id": str(mediaitem_id),
            "quantity": quantity,
            "total": total,
            "paid": False,
            "print_status": "ready",
            "attempt": 0,
        }
    logger.info(f"Created print QRIS {qr_code_id} (ref {reference_id}), payment_id={payment_id}, qty={quantity}, total={total}")

    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=3)
    qr.add_data(qr_string)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    qr_data_url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()

    return {
        "payment_id": payment_id,
        "qr_image": qr_data_url,
        "total_amount": total,
        "quantity": quantity,
        "price_per_copy": cfg.print_price_per_copy,
    }


@payment_router.get("/print/status/{payment_id}")
def get_print_payment_status(payment_id: str):
    """Poll print payment status. Returns {status: pending|paid, mediaitem_id, quantity}."""
    payment = _print_payments.get(payment_id)
    if payment is None:
        raise HTTPException(status_code=404, detail="Print payment not found.")

    if not payment["paid"]:
        # Fallback poll Xendit directly
        try:
            cfg = appconfig.xendit
            resp = http_client.get(
                XENDIT_QRCODE_GET_URL.format(qr_id=payment["xendit_id"]),
                auth=(cfg.secret_key, ""),
                timeout=5,
                headers={"api-version": "2022-07-31"},
            )
            if resp.status_code == 200:
                for p in resp.json().get("data", []):
                    if p.get("status", "").upper() in ("COMPLETED", "SUCCEEDED"):
                        with _print_lock:
                            payment["paid"] = True
                        logger.info(f"Fallback poll: print payment {payment_id} marked paid")
                        break
        except Exception as exc:
            logger.warning(f"Print payment poll failed: {exc}")

    with _print_lock:
        if not payment["paid"]:
            return {"status": "pending"}
        return _paid_print_status(payment)


def _paid_print_status(payment: dict) -> dict:
    return {"status": "paid", **{key: payment[key] for key in ("mediaitem_id", "quantity", "print_status", "attempt")}}


@payment_router.post("/print/submit/{payment_id}")
def submit_paid_print(payment_id: str, attempt: int = 0):
    """Claim once per attempt. A failed command requires an explicit retry with the next attempt number."""
    with _print_lock:
        payment = _print_payments.get(payment_id)
        if payment is None:
            raise HTTPException(status_code=404, detail="Print payment not found.")
        if not payment["paid"]:
            raise HTTPException(status_code=402, detail="Payment pending.")
        if payment["print_status"] in ("printing", "submitted") or attempt != payment["attempt"]:
            return _paid_print_status(payment)
        payment["print_status"] = "printing"
        payment["attempt"] += 1

    try:
        item = _print_item(uuid.UUID(payment["mediaitem_id"]))
        container.share_service.share(item, PRINT_COPIES_ACTION, {"copies": str(payment["quantity"])})
    except Exception:
        logger.exception("Print command failed for payment %s", payment_id)
        with _print_lock:
            payment["print_status"] = "failed"
        raise HTTPException(status_code=503, detail="Perintah cetak gagal. Periksa printer sebelum mencoba lagi.") from None

    with _print_lock:
        payment["print_status"] = "submitted"
        return _paid_print_status(payment)


# ---------------------------------------------------------------------------
# Dev bypass (development only)
# ---------------------------------------------------------------------------


@payment_router.post("/session/bypass")
def bypass_session_payment(quantity: int = 1):
    """Create a session instantly without payment. Requires dev_bypass_payment=true in config.
    quantity: number of time units (used when payment_unit_minutes > 0)."""
    if not appconfig.xendit.enabled:
        raise HTTPException(status_code=403, detail="Paywall is not enabled.")
    if not appconfig.xendit.session_payment_enabled:
        raise HTTPException(status_code=403, detail="Session payment is not enabled.")
    if not appconfig.xendit.dev_bypass_payment:
        raise HTTPException(status_code=403, detail="Dev bypass is not enabled.")

    from ..services.session_service import session_service

    cfg = appconfig.xendit
    quantity = max(1, min(quantity, 60))

    # Resolve duration: per-unit pricing takes priority over global default
    if cfg.payment_unit_minutes > 0 and cfg.payment_unit_price > 0:
        duration_minutes = cfg.payment_unit_minutes * quantity
    else:
        duration_minutes = cfg.session_duration_minutes

    token, remaining_seconds = session_service.create_dev_session(duration_minutes=duration_minutes)
    logger.info(f"Dev bypass session created, duration={duration_minutes}min (qty={quantity}).")
    return {"status": "paid", "token": token, "remaining_seconds": remaining_seconds}


# ---------------------------------------------------------------------------
# Session extend (add time to existing session)
# ---------------------------------------------------------------------------


@payment_router.post("/session/extend-create")
def create_extend_payment(request: Request, quantity: int = 1):
    """Create a QRIS payment to extend the current session. Requires an active pb_session cookie."""
    if not appconfig.xendit.enabled:
        raise HTTPException(status_code=403, detail="Paywall is not enabled.")
    if not appconfig.xendit.session_payment_enabled:
        raise HTTPException(status_code=403, detail="Session payment is not enabled.")

    cfg = appconfig.xendit
    if not cfg.secret_key:
        raise HTTPException(status_code=500, detail="Xendit secret_key is not configured.")

    from ..services.session_service import session_service

    session_token = request.cookies.get("pb_session", "")
    if not session_service.is_valid(session_token):
        raise HTTPException(status_code=401, detail="No valid session to extend.")

    quantity = max(1, min(quantity, 60))

    if cfg.payment_unit_minutes > 0 and cfg.payment_unit_price > 0:
        extra_minutes = cfg.payment_unit_minutes * quantity
        amount = cfg.payment_unit_price * quantity
    else:
        extra_minutes = cfg.session_duration_minutes
        amount = cfg.invoice_amount

    reference_id = f"extend-{uuid.uuid4()}"
    payload = {
        "reference_id": reference_id,
        "type": "DYNAMIC",
        "currency": "IDR",
        "amount": amount,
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

    extend_payment_id = session_service.create_extend_payment(qr_code_id, session_token, extra_minutes)
    logger.info(f"Created extend QRIS {qr_code_id}, extend_payment_id={extend_payment_id}, extra={extra_minutes}min")

    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=3)
    qr.add_data(qr_string)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    qr_data_url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()

    return {
        "extend_payment_id": extend_payment_id,
        "qr_image": qr_data_url,
        "amount": amount,
        "extra_minutes": extra_minutes,
    }


@payment_router.get("/session/extend-status/{extend_payment_id}")
def get_extend_status(extend_payment_id: str):
    """Poll extend payment status. If paid, extends the session and returns new remaining_seconds."""
    from ..services.session_service import session_service

    ep = session_service.get_extend_payment(extend_payment_id)
    if ep is None:
        raise HTTPException(status_code=404, detail="Extend payment not found.")

    if not ep["paid"]:
        qr_id = ep.get("xendit_id", "")
        if qr_id:
            try:
                cfg = appconfig.xendit
                resp = http_client.get(
                    XENDIT_QRCODE_GET_URL.format(qr_id=qr_id),
                    auth=(cfg.secret_key, ""),
                    timeout=5,
                    headers={"api-version": "2022-07-31"},
                )
                if resp.status_code == 200:
                    for p in resp.json().get("data", []):
                        if p.get("status", "").upper() in ("COMPLETED", "SUCCEEDED"):
                            session_service.mark_extend_paid(qr_id)
                            break
            except Exception as exc:
                logger.warning(f"Extend poll failed for qr_id={qr_id}: {exc}")

    if not ep["paid"]:
        return {"status": "pending"}

    new_remaining = session_service.apply_extend_payment(extend_payment_id)
    if new_remaining is None:
        raise HTTPException(status_code=410, detail="Session expired before extension could be applied.")

    return {"status": "paid", "remaining_seconds": new_remaining}


@payment_router.post("/session/end")
def end_session(request: Request):
    """Explicit end-session: abort any running job and invalidate the token.

    Prevents leftover workflow state from leaking into the next session — e.g.
    user ends while in photo-preview, immediately starts a new session, and
    the SSE stream replays the old `present` state.
    """
    from ..services.session_service import session_service

    session_token = request.cookies.get("pb_session", "")
    cleared_job = False
    try:
        cleared_job = container.processing_service.force_end_session()
    except Exception as exc:
        logger.exception(exc)
        # Don't fail the request — still invalidate the token below.

    invalidated = session_service.invalidate(session_token) if session_token else False
    logger.info(f"End-session: token_invalidated={invalidated} workflow_cleared={cleared_job}")
    return {"status": "ended", "workflow_cleared": cleared_job, "token_invalidated": invalidated}


@payment_router.post("/session/extend-bypass")
def bypass_extend_payment(request: Request, quantity: int = 1):
    """Instantly extend session without payment (dev bypass only)."""
    if not appconfig.xendit.dev_bypass_payment:
        raise HTTPException(status_code=403, detail="Dev bypass is not enabled.")

    from ..services.session_service import session_service

    session_token = request.cookies.get("pb_session", "")
    if not session_service.is_valid(session_token):
        raise HTTPException(status_code=401, detail="No valid session to extend.")

    cfg = appconfig.xendit
    quantity = max(1, min(quantity, 60))

    if cfg.payment_unit_minutes > 0 and cfg.payment_unit_price > 0:
        extra_minutes = cfg.payment_unit_minutes * quantity
    else:
        extra_minutes = cfg.session_duration_minutes

    new_remaining = session_service.extend_session(session_token, extra_minutes * 60)
    logger.info(f"Dev bypass extended session, extra={extra_minutes}min, new_remaining={new_remaining}s")
    return {"status": "paid", "remaining_seconds": new_remaining}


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
        if qr_status in ("COMPLETED", "SUCCEEDED") and qr_id:
            # Mark session payment if any
            from ..services.session_service import session_service

            if not session_service.mark_xendit_id_paid(qr_id):
                session_service.mark_extend_paid(qr_id)
            # Mark print payment if any
            with _print_lock:
                for p in _print_payments.values():
                    if p["xendit_id"] == qr_id:
                        p["paid"] = True
                        logger.info(f"QRIS print payment completed for qr_id={qr_id}")
                        break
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
