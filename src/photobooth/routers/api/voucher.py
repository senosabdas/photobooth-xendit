"""Voucher API — public validate + admin CRUD."""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ...services.voucher_service import voucher_service

voucher_router = APIRouter(prefix="/api/voucher", tags=["voucher"])


# ---------------------------------------------------------------------------
# Public
# ---------------------------------------------------------------------------


class ValidateRequest(BaseModel):
    code: str
    original_amount: int


@voucher_router.post("/validate")
def validate_voucher(body: ValidateRequest):
    """Validate a voucher code. Does not redeem it yet."""
    return voucher_service.validate(body.code, body.original_amount)


# ---------------------------------------------------------------------------
# Admin
# ---------------------------------------------------------------------------


class VoucherCreate(BaseModel):
    code: str
    discount_value: int
    max_uses: int = 1          # 0 = unlimited
    expires_at: Optional[datetime] = None


@voucher_router.get("/admin/list")
def list_vouchers():
    vouchers = voucher_service.list_all()
    return [
        {
            "id": str(v.id),
            "code": v.code,
            "discount_value": v.discount_value,
            "max_uses": v.max_uses,
            "used_count": v.used_count,
            "is_active": v.is_active,
            "expires_at": v.expires_at.isoformat() if v.expires_at else None,
            "created_at": v.created_at.isoformat(),
        }
        for v in vouchers
    ]


@voucher_router.post("/admin/create", status_code=201)
def create_voucher(body: VoucherCreate):
    try:
        v = voucher_service.create(
            code=body.code,
            discount_value=body.discount_value,
            max_uses=body.max_uses,
            expires_at=body.expires_at,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"id": str(v.id), "code": v.code, "discount_value": v.discount_value}


@voucher_router.delete("/admin/{code}", status_code=204)
def delete_voucher(code: str):
    if not voucher_service.delete(code):
        raise HTTPException(status_code=404, detail="Voucher tidak ditemukan.")


@voucher_router.patch("/admin/{code}/toggle")
def toggle_voucher(code: str):
    vouchers = voucher_service.list_all()
    target = next((v for v in vouchers if v.code == code.upper()), None)
    if not target:
        raise HTTPException(status_code=404, detail="Voucher tidak ditemukan.")
    voucher_service.set_active(code, not target.is_active)
    return {"code": code.upper(), "is_active": not target.is_active}
