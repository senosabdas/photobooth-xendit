"""Voucher service — validate and redeem discount vouchers."""

import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import update
from sqlalchemy.orm import Session

from ..database.database import engine
from ..database.models import Voucher

logger = logging.getLogger(__name__)


class VoucherService:
    def validate(self, code: str, original_amount: int) -> dict:
        """
        Validate a voucher code against an amount.
        Returns dict: {valid, discount_value, final_amount, message}
        Does NOT redeem — call redeem() after payment succeeds.
        """
        code = code.strip().upper()
        with Session(engine) as db:
            voucher = db.query(Voucher).filter_by(code=code).first()

        if not voucher:
            return {"valid": False, "message": "Kode voucher tidak ditemukan."}

        if not voucher.is_active:
            return {"valid": False, "message": "Voucher sudah tidak aktif."}

        if voucher.max_uses > 0 and voucher.used_count >= voucher.max_uses:
            return {"valid": False, "message": "Voucher sudah habis digunakan."}

        if voucher.expires_at and datetime.now(UTC) > voucher.expires_at:
            return {"valid": False, "message": "Voucher sudah kadaluarsa."}

        discount = min(voucher.discount_value, original_amount)
        final_amount = max(0, original_amount - discount)

        return {
            "valid": True,
            "voucher_id": str(voucher.id),
            "code": voucher.code,
            "discount_value": discount,
            "final_amount": final_amount,
            "message": f"Diskon Rp {discount:,} berhasil diterapkan.",
        }

    def redeem(self, code: str) -> bool:
        """Increment used_count. Call this only after payment succeeds."""
        code = code.strip().upper()
        with Session(engine) as db:
            result = db.execute(
                update(Voucher)
                .where(Voucher.code == code, (Voucher.max_uses == 0) | (Voucher.used_count < Voucher.max_uses))
                .values(used_count=Voucher.used_count + 1)
            )
            db.commit()
            return result.rowcount == 1

    # --- Admin ---

    def create(self, code: str, discount_value: int, max_uses: int = 1, expires_at: datetime | None = None) -> Voucher:
        code = code.strip().upper()
        with Session(engine) as db:
            existing = db.query(Voucher).filter_by(code=code).first()
            if existing:
                raise ValueError(f"Kode voucher '{code}' sudah ada.")
            v = Voucher(
                id=uuid.uuid4(),
                code=code,
                discount_value=discount_value,
                max_uses=max_uses,
                expires_at=expires_at,
            )
            db.add(v)
            db.commit()
            db.refresh(v)
            logger.info(f"Voucher created: {code}, discount={discount_value}, max_uses={max_uses}")
            return v

    def list_all(self) -> list[Voucher]:
        with Session(engine) as db:
            return db.query(Voucher).order_by(Voucher.created_at.desc()).all()

    def set_active(self, code: str, active: bool) -> bool:
        code = code.strip().upper()
        with Session(engine) as db:
            v = db.query(Voucher).filter_by(code=code).first()
            if not v:
                return False
            v.is_active = active
            db.commit()
            return True

    def delete(self, code: str) -> bool:
        code = code.strip().upper()
        with Session(engine) as db:
            v = db.query(Voucher).filter_by(code=code).first()
            if not v:
                return False
            db.delete(v)
            db.commit()
            return True


voucher_service = VoucherService()
