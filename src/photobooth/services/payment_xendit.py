"""Xendit payment service for photobooth paywall."""

import logging
import uuid

import requests
from sqlalchemy.orm import Session

from ..appconfig import appconfig
from ..database.database import engine
from ..database.models import Payment

logger = logging.getLogger(__name__)

XENDIT_INVOICE_URL = "https://api.xendit.co/v2/invoices"


class PaymentXenditService:
    def create_invoice(self, mediaitem_id: uuid.UUID) -> dict:
        """Create Xendit invoice for a media item. Returns dict with invoice_id, payment_url, status."""
        cfg = appconfig.xendit

        if not cfg.secret_key:
            raise ValueError("Xendit secret_key is not configured.")

        external_id = f"photobooth-{mediaitem_id}"

        payload = {
            "external_id": external_id,
            "amount": cfg.invoice_amount,
            "description": cfg.invoice_description,
            "currency": "IDR",
        }
        if cfg.success_redirect_url:
            payload["success_redirect_url"] = cfg.success_redirect_url

        response = requests.post(
            XENDIT_INVOICE_URL,
            json=payload,
            auth=(cfg.secret_key, ""),
            timeout=10,
        )
        response.raise_for_status()
        data = response.json()

        invoice_id = data["id"]
        payment_url = data["invoice_url"]

        with Session(engine) as session:
            payment = Payment(
                mediaitem_id=mediaitem_id,
                xendit_invoice_id=invoice_id,
                payment_url=payment_url,
                amount=cfg.invoice_amount,
                status="pending",
            )
            session.add(payment)
            session.commit()

        logger.info(f"Created Xendit invoice {invoice_id} for mediaitem {mediaitem_id}")
        return {"invoice_id": invoice_id, "payment_url": payment_url, "amount": cfg.invoice_amount, "status": "pending"}

    def get_payment_status(self, mediaitem_id: uuid.UUID) -> str | None:
        """Return latest payment status for a media item, or None if no payment exists."""
        with Session(engine) as session:
            payment = (
                session.query(Payment)
                .filter(Payment.mediaitem_id == mediaitem_id)
                .order_by(Payment.created_at.desc())
                .first()
            )
            if payment is None:
                return None
            return payment.status

    def is_paid(self, mediaitem_id: uuid.UUID) -> bool:
        return self.get_payment_status(mediaitem_id) == "paid"

    def handle_webhook(self, payload: dict, webhook_token: str) -> bool:
        """Process Xendit webhook callback. Returns True if payment updated successfully."""
        cfg = appconfig.xendit

        if cfg.webhook_token and webhook_token != cfg.webhook_token:
            logger.warning("Xendit webhook token mismatch — request rejected.")
            return False

        invoice_id = payload.get("id")
        status = payload.get("status", "").lower()  # PAID, EXPIRED, etc.

        if not invoice_id:
            logger.warning("Xendit webhook missing invoice id")
            return False

        xendit_status_map = {
            "paid": "paid",
            "settled": "paid",
            "expired": "expired",
            "failed": "failed",
        }
        mapped_status = xendit_status_map.get(status, status)

        with Session(engine) as session:
            payment = session.query(Payment).filter(Payment.xendit_invoice_id == invoice_id).first()
            if payment is None:
                logger.warning(f"Xendit webhook: invoice {invoice_id} not found in DB")
                return False

            payment.status = mapped_status
            session.commit()
            logger.info(f"Updated payment {invoice_id} status to {mapped_status}")

        return True


payment_xendit_service = PaymentXenditService()
