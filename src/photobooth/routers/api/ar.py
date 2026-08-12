"""AR experience API — serves media for the living-print AR feature."""

import io
import math
import uuid

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from PIL import Image, ImageDraw
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...appconfig import appconfig
from ...database.database import engine
from ...database.models import Mediaitem
from ...database.types import MediaitemTypes
from ...services.r2_upload import _make_qr_image

ar_router = APIRouter(prefix="/api/ar", tags=["ar"])

# video > animation: prefer raw camera footage for live-photo AR compositing
_AR_MEDIA_PRIORITY = (MediaitemTypes.video, MediaitemTypes.animation, MediaitemTypes.collage, MediaitemTypes.image)
# Types that carry full layout info (canvas size + QR slot) in pipeline_config
_LAYOUT_TYPES = (MediaitemTypes.collage, MediaitemTypes.image)  # tuple — order matters: collage first


def _extract_layout(pipeline_config: dict) -> dict | None:
    """Extract canvas dimensions, QR slot, and photo slots from pipeline_config.

    Returns dict with canvas_w/h, qr_x/y/w/h, and photo_slots list,
    or None if there is no QR slot or canvas dimensions.
    """
    canvas_w = pipeline_config.get("canvas_width")
    canvas_h = pipeline_config.get("canvas_height")
    if not canvas_w or not canvas_h:
        return None

    defs = pipeline_config.get("merge_definition", [])

    qr_slot = next(
        (s for s in defs if isinstance(s, dict) and s.get("slot_type") == "qr"),
        None,
    )
    if not qr_slot:
        return None

    photo_slots = [
        {
            "x": int(s.get("pos_x", 0)),
            "y": int(s.get("pos_y", 0)),
            "w": int(s.get("width", 0)),
            "h": int(s.get("height", 0)),
            "rotate": float(s.get("rotate", 0) or 0),
        }
        for s in defs
        if isinstance(s, dict) and s.get("slot_type") == "photo"
    ]

    return {
        "canvas_w": int(canvas_w),
        "canvas_h": int(canvas_h),
        "qr_x": int(qr_slot.get("pos_x", 0)),
        "qr_y": int(qr_slot.get("pos_y", 0)),
        "qr_w": int(qr_slot.get("width", 0)),
        "qr_h": int(qr_slot.get("height", 0)),
        "photo_slots": photo_slots,
    }


_VIDEO_EXTS = {".mp4", ".webm", ".mov"}


def _get_item_and_siblings(mediaitem_id: uuid.UUID) -> tuple[Mediaitem, dict[str, Mediaitem]]:
    """Return (item, by_type_dict) for the given mediaitem_id.

    Within the same media_type, prefer video-format files (mp4/webm) over
    image-format (webp/gif) so AR gets the best playable media.
    """
    with Session(engine) as session:
        item = session.get(Mediaitem, mediaitem_id)
        if item is None:
            raise HTTPException(status_code=404, detail="Media item not found.")

        if item.job_identifier is not None:
            siblings = list(
                session.scalars(select(Mediaitem).where(Mediaitem.job_identifier == item.job_identifier)).all()
            )
        else:
            siblings = [item]

    def _is_video_file(m: Mediaitem) -> bool:
        return m.processed is not None and m.processed.suffix.lower() in _VIDEO_EXTS

    by_type: dict[str, Mediaitem] = {}
    for s in siblings:
        key = s.media_type.value
        if key not in by_type:
            by_type[key] = s
        elif not _is_video_file(by_type[key]) and _is_video_file(s):
            # Upgrade: prefer mp4 over webp/gif within same type
            by_type[key] = s

    return item, by_type


def _media_format(item: Mediaitem) -> str:
    """Return actual file format: 'mp4', 'webp', 'gif', 'jpg', etc."""
    if item.processed and item.processed.suffix:
        return item.processed.suffix.lstrip(".").lower()
    return "unknown"


@ar_router.get("/{mediaitem_id}/media")
def get_ar_media(mediaitem_id: uuid.UUID):
    """Return AR media + print layout info for the given mediaitem.

    - media_url / media_type: best playback media (animation > video > collage > image)
    - layout: canvas dimensions and QR slot coordinates in print-pixels, so the
      client can compute the exact print bounding box from the detected QR corners.
      Null when no QR slot is defined in the layout.
    """
    item, by_type = _get_item_and_siblings(mediaitem_id)

    # AR playback: animation > video > collage > image
    ar_item = next((by_type[t.value] for t in _AR_MEDIA_PRIORITY if t.value in by_type), item)

    # Print frame (still image for desktop display): collage > image
    print_item = next((by_type[t.value] for t in _LAYOUT_TYPES if t.value in by_type), item)

    # Extract layout from print frame item
    layout = _extract_layout(print_item.pipeline_config or {})
    if layout is None:
        layout = _extract_layout(item.pipeline_config or {})

    return {
        "item_id": str(mediaitem_id),
        "ar_item_id": str(ar_item.id),
        "media_url": f"/media/full/{ar_item.id}",
        "media_type": ar_item.media_type.value,
        "media_format": _media_format(ar_item),  # actual file format: mp4, webp, gif, jpg
        "print_item_id": str(print_item.id),
        "print_url": f"/media/full/{print_item.id}",
        "layout": layout,
    }


@ar_router.get("/{mediaitem_id}/qr.png")
def get_ar_qr(mediaitem_id: uuid.UUID, request: Request):
    """Return a QR code PNG for the AR experience URL of this mediaitem."""
    with Session(engine) as session:
        item = session.get(Mediaitem, mediaitem_id)
        if item is None:
            raise HTTPException(status_code=404, detail="Media item not found.")

    base = (appconfig.r2.ar_experience_base_url or "").rstrip("/")
    if not base:
        base = str(request.base_url).rstrip("/")

    ar_url = f"{base}/ar/{mediaitem_id}"

    qr_img = _make_qr_image(ar_url, size_px=300)
    buf = io.BytesIO()
    qr_img.convert("RGB").save(buf, format="PNG")
    return Response(content=buf.getvalue(), media_type="image/png")


@ar_router.get("/{mediaitem_id}/print-preview.jpg")
def get_ar_print_preview(mediaitem_id: uuid.UUID, request: Request):
    """Return the print image with the AR QR code composited in-place.

    Opens the print item's processed file, overlays the AR QR at the slot
    position (or bottom-right corner fallback), returns JPEG in-memory.
    Desktop view uses this as a single <img> — no canvas, no CSS tricks.
    """
    item, by_type = _get_item_and_siblings(mediaitem_id)

    print_item = next((by_type[t.value] for t in _LAYOUT_TYPES if t.value in by_type), item)

    # Resolve the AR URL
    base = (appconfig.r2.ar_experience_base_url or "").rstrip("/")
    if not base:
        base = str(request.base_url).rstrip("/")
    ar_url = f"{base}/ar/{mediaitem_id}"

    # Open the print image
    print_path = print_item.processed
    if not print_path or not print_path.exists():
        raise HTTPException(status_code=404, detail="Print image not available.")

    with Image.open(print_path) as img:
        base_img = img.convert("RGBA")

    w, h = base_img.size

    # Determine QR placement from layout or fallback corner
    layout = _extract_layout(print_item.pipeline_config or {})

    if layout and layout["qr_w"] > 0:
        slot_w = layout["qr_w"]
        slot_h = layout["qr_h"]
        qr_size = max(40, min(slot_w, slot_h))
        # Center QR within the slot (same as _apply_qr_overlay)
        paste_x = layout["qr_x"] + (slot_w - qr_size) // 2
        paste_y = layout["qr_y"] + (slot_h - qr_size) // 2
    else:
        # Fallback: bottom-right, 22% of shorter side
        qr_size = max(60, int(min(w, h) * 0.22))
        margin = int(min(w, h) * 0.03)
        paste_x = w - qr_size - margin
        paste_y = h - qr_size - margin

    qr_img = _make_qr_image(ar_url, size_px=qr_size)
    base_img.paste(qr_img, (paste_x, paste_y))

    buf = io.BytesIO()
    base_img.convert("RGB").save(buf, format="JPEG", quality=88)
    buf.seek(0)
    return Response(
        content=buf.getvalue(),
        media_type="image/jpeg",
        headers={"Cache-Control": "no-store"},
    )


@ar_router.get("/{mediaitem_id}/frame-overlay.png")
def get_ar_frame_overlay(mediaitem_id: uuid.UUID):
    """Return the print frame with photo slot areas made transparent (RGBA PNG).

    The client draws live video footage into the transparent slots, then composites
    this frame PNG on top — giving "video playing inside the decorative frame" effect.
    Cached for 5 minutes since the print layout never changes.
    """
    item, by_type = _get_item_and_siblings(mediaitem_id)
    print_item = next((by_type[t.value] for t in _LAYOUT_TYPES if t.value in by_type), item)

    print_path = print_item.processed
    if not print_path or not print_path.exists():
        raise HTTPException(status_code=404, detail="Print image not available.")

    layout = _extract_layout(print_item.pipeline_config or {})
    photo_slots = layout["photo_slots"] if layout else []

    with Image.open(print_path) as img:
        frame = img.convert("RGBA")

    if photo_slots:
        # Build alpha mask: white = keep frame decoration, black = cut out photo slots
        mask = Image.new("L", frame.size, 255)
        draw = ImageDraw.Draw(mask)
        for slot in photo_slots:
            x, y, w, h = slot["x"], slot["y"], slot["w"], slot["h"]
            rotate = slot["rotate"]
            if abs(rotate) < 0.01:
                draw.rectangle([x, y, x + w, y + h], fill=0)
            else:
                cx, cy = x + w / 2, y + h / 2
                rad = math.radians(rotate)
                cos_r, sin_r = math.cos(rad), math.sin(rad)
                corners = [
                    (cx + px * cos_r - py * sin_r, cy + px * sin_r + py * cos_r)
                    for px, py in [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)]
                ]
                draw.polygon(corners, fill=0)
        frame.putalpha(mask)

    buf = io.BytesIO()
    frame.save(buf, format="PNG")
    buf.seek(0)
    return Response(
        content=buf.getvalue(),
        media_type="image/png",
        headers={"Cache-Control": "max-age=300"},
    )
