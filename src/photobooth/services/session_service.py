"""Session service — manages timed sessions granted after Xendit payment."""

import logging
import secrets
import time
import uuid
from threading import RLock

logger = logging.getLogger(__name__)


class SessionService:
    def __init__(self):
        self._lock = RLock()
        # token -> expires_at (epoch float)
        self._sessions: dict[str, float] = {}
        # session_payment_id -> {invoice_id, payment_url, paid, duration_minutes}
        self._session_payments: dict[str, dict] = {}
        # extend_payment_id -> {xendit_id, session_token, extra_minutes, paid}
        self._extend_payments: dict[str, dict] = {}

    # --- Session payment ---

    def create_session_payment(self, xendit_id: str, payment_url: str, duration_minutes: int = 0, voucher_code: str | None = None) -> str:
        """xendit_id can be invoice_id or qr_code_id.
        duration_minutes: if > 0, overrides global session_duration_minutes for this session."""
        with self._lock:
            session_payment_id = str(uuid.uuid4())
            self._session_payments[session_payment_id] = {
                "xendit_id": xendit_id,
                "payment_url": payment_url,
                "paid": False,
                "duration_minutes": duration_minutes,
                "voucher_code": voucher_code,
            }
            logger.info(f"Created session payment {session_payment_id} for xendit_id {xendit_id}, duration={duration_minutes or 'global'}min")
            return session_payment_id

    def mark_xendit_id_paid(self, xendit_id: str) -> bool:
        with self._lock:
            for spid, data in self._session_payments.items():
                if data["xendit_id"] == xendit_id:
                    if data["paid"]:
                        return True
                    if code := data.get("voucher_code"):
                        from .voucher_service import voucher_service

                        # Honor a completed payment even if the voucher was removed or exhausted meanwhile.
                        if not voucher_service.redeem(code):
                            logger.warning("Voucher no longer available for paid session %s", spid)
                    data["paid"] = True
                    logger.info(f"Marked session payment {spid} (xendit_id {xendit_id}) as paid")
                    return True
            return False

    # Keep old name as alias
    def mark_invoice_paid(self, invoice_id: str) -> bool:
        return self.mark_xendit_id_paid(invoice_id)

    def get_session_payment(self, session_payment_id: str) -> dict | None:
        return self._session_payments.get(session_payment_id)

    def create_session_from_payment(self, session_payment_id: str) -> tuple[str, int] | None:
        """Create at most one session per paid payment. Returns (token, remaining_seconds) or None."""
        with self._lock:
            payment = self._session_payments.get(session_payment_id)
            if not payment or not payment["paid"]:
                return None
            if token := payment.get("session_token"):
                if not self.is_valid(token):
                    return None
                return token, self.get_remaining_seconds(token)

            # Use per-payment duration if set, otherwise fall back to global config
            payment_duration_min = payment.get("duration_minutes", 0)
            if payment_duration_min and payment_duration_min > 0:
                duration = payment_duration_min * 60
            else:
                from ..appconfig import appconfig

                duration = appconfig.xendit.session_duration_minutes * 60

            token = secrets.token_urlsafe(32)
            payment["session_token"] = token
            self._sessions[token] = time.time() + duration
            logger.info(f"Created session from payment {session_payment_id}, expires in {duration}s ({duration // 60}min)")
        self._cleanup_inactive_session_media()
        return token, duration

    # --- Extend session ---

    def create_extend_payment(self, xendit_id: str, session_token: str, extra_minutes: int) -> str:
        """Register an extend payment. Returns extend_payment_id."""
        with self._lock:
            extend_payment_id = str(uuid.uuid4())
            self._extend_payments[extend_payment_id] = {
                "xendit_id": xendit_id,
                "session_token": session_token,
                "extra_minutes": extra_minutes,
                "paid": False,
            }
            logger.info(f"Created extend payment {extend_payment_id} for token ...{session_token[-6:]}, extra={extra_minutes}min")
            return extend_payment_id

    def mark_extend_paid(self, xendit_id: str) -> bool:
        with self._lock:
            for ep in self._extend_payments.values():
                if ep["xendit_id"] == xendit_id:
                    ep["paid"] = True
                    return True
            return False

    def get_extend_payment(self, extend_payment_id: str) -> dict | None:
        return self._extend_payments.get(extend_payment_id)

    def apply_extend_payment(self, extend_payment_id: str) -> int | None:
        """If extend payment is paid, add time to existing session. Returns new remaining_seconds or None."""
        with self._lock:
            ep = self._extend_payments.get(extend_payment_id)
            if not ep or not ep["paid"]:
                return None
            token = ep["session_token"]
            if ep.get("applied"):
                return self.get_remaining_seconds(token) if self.is_valid(token) else None
            remaining = self.extend_session(token, ep["extra_minutes"] * 60)
            if remaining is not None:
                ep["applied"] = True
            return remaining

    def extend_session(self, token: str, extra_seconds: int) -> int | None:
        """Add extra_seconds to an existing valid session. Returns new remaining_seconds or None if invalid."""
        with self._lock:
            if token not in self._sessions:
                return None
            now = time.time()
            # A first confirmation may arrive just after the timer runs out.
            new_expiry = max(self._sessions[token], now) + extra_seconds
            self._sessions[token] = new_expiry
            remaining = max(0, int(new_expiry - now))
            logger.info(f"Extended session ...{token[-6:]}, added {extra_seconds}s, new remaining={remaining}s")
            return remaining

    def create_dev_session(self, duration_minutes: int = 0) -> tuple[str, int]:
        """Directly create a session without payment (dev bypass only).
        duration_minutes: if > 0, overrides global session_duration_minutes."""
        with self._lock:
            from ..appconfig import appconfig

            if duration_minutes and duration_minutes > 0:
                duration = duration_minutes * 60
            else:
                duration = appconfig.xendit.session_duration_minutes * 60
            token = secrets.token_urlsafe(32)
            self._sessions[token] = time.time() + duration
            logger.info(f"Created dev bypass session, expires in {duration}s ({duration // 60}min)")
        self._cleanup_inactive_session_media()
        return token, duration

    # --- Session validation ---

    def is_valid(self, token: str) -> bool:
        with self._lock:
            if not token or token not in self._sessions:
                return False
            if time.time() >= self._sessions[token]:
                del self._sessions[token]
                return False
            return True

    def get_remaining_seconds(self, token: str) -> int:
        with self._lock:
            if not self.is_valid(token):
                return 0
            return max(0, int(self._sessions[token] - time.time()))

    def invalidate(self, token: str) -> bool:
        """Force-delete a session token (used by explicit end-session flow)."""
        with self._lock:
            if token in self._sessions:
                del self._sessions[token]
                logger.info(f"Invalidated session ...{token[-6:]}")
                return True
            return False

    # --- Booth status ---

    def is_busy(self) -> bool:
        """True if there is at least one active (non-expired) session."""
        with self._lock:
            now = time.time()
            expired = [t for t, exp in self._sessions.items() if now >= exp]
            for t in expired:
                del self._sessions[t]
            return len(self._sessions) > 0

    def active_session_count(self) -> int:
        with self._lock:
            now = time.time()
            return sum(1 for exp in self._sessions.values() if now < exp)

    def get_active_token(self) -> str | None:
        """Return the first non-expired session token, or None."""
        with self._lock:
            now = time.time()
            for token, exp in self._sessions.items():
                if now < exp:
                    return token
            return None

    def get_active_tokens(self) -> set[str]:
        with self._lock:
            now = time.time()
            return {t for t, exp in self._sessions.items() if now < exp}

    def _cleanup_inactive_session_media(self) -> None:
        """Delete mediaitems from expired sessions. Called when a new session starts."""
        try:
            from ..container import container

            if container.mediacollection_service.is_running():
                container.mediacollection_service.cleanup_inactive_sessions(self.get_active_tokens())
        except Exception as exc:
            logger.warning(f"cleanup_inactive_session_media failed: {exc}")


session_service = SessionService()
