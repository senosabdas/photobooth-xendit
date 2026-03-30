"""Session service — manages timed sessions granted after Xendit payment."""

import logging
import secrets
import time
import uuid
from typing import Optional

logger = logging.getLogger(__name__)


class SessionService:
    def __init__(self):
        # token -> expires_at (epoch float)
        self._sessions: dict[str, float] = {}
        # session_payment_id -> {invoice_id, payment_url, paid}
        self._session_payments: dict[str, dict] = {}

    # --- Session payment ---

    def create_session_payment(self, xendit_id: str, payment_url: str) -> str:
        """xendit_id can be invoice_id or qr_code_id."""
        session_payment_id = str(uuid.uuid4())
        self._session_payments[session_payment_id] = {
            "xendit_id": xendit_id,
            "payment_url": payment_url,
            "paid": False,
        }
        logger.info(f"Created session payment {session_payment_id} for xendit_id {xendit_id}")
        return session_payment_id

    def mark_xendit_id_paid(self, xendit_id: str) -> bool:
        for spid, data in self._session_payments.items():
            if data["xendit_id"] == xendit_id:
                data["paid"] = True
                logger.info(f"Marked session payment {spid} (xendit_id {xendit_id}) as paid")
                return True
        return False

    # Keep old name as alias
    def mark_invoice_paid(self, invoice_id: str) -> bool:
        return self.mark_xendit_id_paid(invoice_id)

    def get_session_payment(self, session_payment_id: str) -> Optional[dict]:
        return self._session_payments.get(session_payment_id)

    def create_session_from_payment(self, session_payment_id: str) -> Optional[tuple[str, int]]:
        """If payment is paid, create a new session. Returns (token, remaining_seconds) or None."""
        payment = self._session_payments.get(session_payment_id)
        if not payment or not payment["paid"]:
            return None
        from ..appconfig import appconfig

        duration = appconfig.xendit.session_duration_minutes * 60
        token = secrets.token_urlsafe(32)
        self._sessions[token] = time.time() + duration
        logger.info(f"Created session from payment {session_payment_id}, expires in {duration}s")
        return token, duration

    # --- Session validation ---

    def is_valid(self, token: str) -> bool:
        if not token or token not in self._sessions:
            return False
        if time.time() > self._sessions[token]:
            del self._sessions[token]
            return False
        return True

    def get_remaining_seconds(self, token: str) -> int:
        if not self.is_valid(token):
            return 0
        return max(0, int(self._sessions[token] - time.time()))


session_service = SessionService()
