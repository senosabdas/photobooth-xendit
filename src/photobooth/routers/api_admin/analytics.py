"""Analytics API — summary stats for admin dashboard."""

import logging
from datetime import date, timedelta

from fastapi import APIRouter
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from ...database.database import engine
from ...database.models import Mediaitem, Payment, UsageStats, Voucher

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/analytics", tags=["admin", "analytics"])


@router.get("/summary")
def get_analytics_summary() -> dict:
    with Session(engine) as db:
        # ── Revenue ──────────────────────────────────────────────────
        total_revenue = db.execute(
            select(func.sum(Payment.amount)).where(Payment.status == "paid")
        ).scalar() or 0

        total_orders = db.execute(
            select(func.count(Payment.id)).where(Payment.status == "paid")
        ).scalar() or 0

        pending_orders = db.execute(
            select(func.count(Payment.id)).where(Payment.status == "pending")
        ).scalar() or 0

        expired_orders = db.execute(
            select(func.count(Payment.id)).where(Payment.status == "expired")
        ).scalar() or 0

        # ── Media breakdown ──────────────────────────────────────────
        media_counts_rows = db.execute(
            select(Mediaitem.media_type, func.count(Mediaitem.id)).group_by(Mediaitem.media_type)
        ).all()
        media_counts = {str(row[0].value): row[1] for row in media_counts_rows}
        total_captures = sum(media_counts.values())

        # ── Popular frames (collage only, grouped by canvas dims + slot count) ──
        popular_frames_rows = db.execute(
            text("""
                SELECT
                    json_extract(pipeline_config, '$.canvas_width') AS w,
                    json_extract(pipeline_config, '$.canvas_height') AS h,
                    json_array_length(pipeline_config, '$.merge_definition') AS slots,
                    COUNT(*) AS cnt
                FROM mediaitems
                WHERE media_type = 'collage'
                  AND pipeline_config IS NOT NULL
                GROUP BY w, h, slots
                ORDER BY cnt DESC
                LIMIT 10
            """)
        ).all()
        popular_frames = [
            {"canvas_width": r[0], "canvas_height": r[1], "slots": r[2], "count": r[3]}
            for r in popular_frames_rows
            if r[0] and r[1]
        ]

        # ── Revenue by day (last 14 days) ────────────────────────────
        revenue_by_day_rows = db.execute(
            text("""
                SELECT DATE(created_at) AS day, SUM(amount) AS total
                FROM payments
                WHERE status = 'paid'
                  AND created_at >= DATE('now', '-14 days')
                GROUP BY day
                ORDER BY day ASC
            """)
        ).all()
        revenue_by_day = [{"date": str(r[0]), "amount": int(r[1])} for r in revenue_by_day_rows]

        # ── Usage stats (actions) ────────────────────────────────────
        usage_rows = db.execute(
            select(UsageStats.action, UsageStats.count, UsageStats.last_used_at).order_by(UsageStats.count.desc())
        ).all()
        usage_stats = [
            {"action": r[0], "count": r[1], "last_used_at": r[2].isoformat() if r[2] else None}
            for r in usage_rows
        ]

        # ── Vouchers ─────────────────────────────────────────────────
        voucher_rows = db.execute(
            select(Voucher.code, Voucher.discount_value, Voucher.used_count, Voucher.max_uses, Voucher.is_active)
            .order_by(Voucher.used_count.desc())
        ).all()
        vouchers = [
            {
                "code": r[0],
                "discount_value": r[1],
                "used_count": r[2],
                "max_uses": r[3],
                "is_active": r[4],
            }
            for r in voucher_rows
        ]

        # ── Avg order value ──────────────────────────────────────────
        avg_order_value = int(total_revenue / total_orders) if total_orders else 0

    return {
        "revenue": {
            "total": total_revenue,
            "total_orders": total_orders,
            "pending_orders": pending_orders,
            "expired_orders": expired_orders,
            "avg_order_value": avg_order_value,
            "by_day": revenue_by_day,
        },
        "captures": {
            "total": total_captures,
            "by_type": media_counts,
        },
        "popular_frames": popular_frames,
        "usage_stats": usage_stats,
        "vouchers": vouchers,
    }
