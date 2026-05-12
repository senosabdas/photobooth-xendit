"""Cloudflare R2 upload service — uploads processed media and generates download QR codes."""

import base64
import io
import logging
import threading
import time
import uuid
from pathlib import Path

import qrcode
from PIL import Image
from sqlalchemy.orm import Session

from ..appconfig import appconfig
from ..database.database import engine
from ..database.models import Cacheditem, CloudUpload, Mediaitem
from .base import BaseService

logger = logging.getLogger(__name__)


def _make_qr_image(url: str, size_px: int) -> Image.Image:
    """Generate a PIL Image of a QR code for the given URL."""
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=2)
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white").convert("RGBA")
    return img.resize((size_px, size_px), Image.LANCZOS)


def _apply_qr_overlay(image_path: Path, url: str, cfg) -> None:
    """Overlay a QR code onto the image file at image_path, saving in-place."""
    with Image.open(image_path) as img:
        orig_mode = img.mode
        base = img.convert("RGBA")

    shorter = min(base.size)
    qr_size = max(40, int(shorter * cfg.qr_overlay_size_percent / 100))
    margin = cfg.qr_overlay_margin_px

    qr_img = _make_qr_image(url, qr_size)

    w, h = base.size
    pos_map = {
        "bottom_right": (w - qr_size - margin, h - qr_size - margin),
        "bottom_left": (margin, h - qr_size - margin),
        "top_right": (w - qr_size - margin, margin),
        "top_left": (margin, margin),
    }
    x, y = pos_map.get(cfg.qr_overlay_position, pos_map["bottom_right"])

    base.paste(qr_img, (x, y), qr_img)

    # Convert back to original mode for saving
    final = base.convert(orig_mode) if orig_mode != "RGBA" else base
    final.save(image_path)


class R2UploadService(BaseService):
    """Uploads processed media items to Cloudflare R2 and optionally overlays a QR code."""

    def __init__(self, mediacollection_service):
        super().__init__()
        self._mediacollection_service = mediacollection_service
        self._pending_qr_id: str | None = None
        self._pending_qr_ts: float = 0.0

    def set_qr_trigger(self, mediaitem_id: str) -> None:
        """Record that a QR trigger was just fired for this item (used for frontend polling)."""
        self._pending_qr_id = mediaitem_id
        self._pending_qr_ts = time.time()

    def get_pending_qr(self) -> dict:
        """Return the most recent QR trigger if it happened within the last 90 seconds."""
        age = time.time() - self._pending_qr_ts
        if self._pending_qr_id and age < 90:
            return {"mediaitem_id": self._pending_qr_id, "triggered_at": self._pending_qr_ts}
        return {"mediaitem_id": None, "triggered_at": 0}

    def start(self):
        super().start()
        cfg = appconfig.r2
        if not cfg.enabled:
            self.disabled()
            logger.info("R2UploadService disabled (r2.enabled=False)")
            return
        if not all([cfg.account_id, cfg.access_key_id, cfg.secret_access_key, cfg.bucket_name, cfg.public_base_url]):
            self.disabled()
            logger.warning("R2UploadService disabled — missing required config fields (account_id, access_key_id, secret_access_key, bucket_name, public_base_url)")
            return
        super().started()
        logger.info("R2UploadService started")

    def stop(self):
        super().stop()
        super().stopped()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def enqueue_upload(self, mediaitem_id: uuid.UUID) -> None:
        """Start background upload for a media item. Returns immediately."""
        t = threading.Thread(target=self._upload_worker, args=(mediaitem_id,), daemon=True)
        t.start()

    def get_upload_record(self, mediaitem_id: uuid.UUID) -> CloudUpload | None:
        with Session(engine) as session:
            return session.query(CloudUpload).filter(CloudUpload.mediaitem_id == mediaitem_id).first()

    def make_qr_data_url(self, public_url: str, size_px: int = 300) -> str:
        """Return a data:image/png;base64,... string for the QR code of public_url."""
        img = _make_qr_image(public_url, size_px)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()

    def upload_file_sync(self, local_path: Path, r2_key: str, content_type: str | None = None) -> str:
        """Upload an arbitrary local file to R2 synchronously. Returns the public URL.
        Raises RuntimeError if R2 is not configured or the upload fails."""
        try:
            import boto3  # noqa: F401
        except ImportError as exc:
            raise RuntimeError("boto3 is not installed. Run: pip install boto3") from exc

        cfg = appconfig.r2
        if not cfg.enabled:
            raise RuntimeError("R2 is not enabled in config")
        if not all([cfg.account_id, cfg.access_key_id, cfg.secret_access_key, cfg.bucket_name, cfg.public_base_url]):
            raise RuntimeError("R2 config is incomplete (account_id, access_key_id, secret_access_key, bucket_name, public_base_url required)")
        if not local_path.is_file():
            raise RuntimeError(f"local file not found: {local_path}")

        import boto3
        endpoint = f"https://{cfg.account_id}.r2.cloudflarestorage.com"
        s3 = boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=cfg.access_key_id,
            aws_secret_access_key=cfg.secret_access_key,
            region_name="auto",
        )
        extra = {"ContentType": content_type} if content_type else {}
        s3.upload_file(str(local_path), cfg.bucket_name, r2_key, ExtraArgs=extra)
        public_url = f"{cfg.public_base_url.rstrip('/')}/{r2_key}"
        logger.info(f"R2 upload (sync) done: {r2_key} → {public_url} ({local_path.stat().st_size} bytes)")
        return public_url

    # ------------------------------------------------------------------
    # Internal worker
    # ------------------------------------------------------------------

    def _upload_worker(self, mediaitem_id: uuid.UUID) -> None:
        try:
            import boto3
            from botocore.exceptions import BotoCoreError, ClientError
        except ImportError:
            logger.error("boto3 is not installed. Run: pip install boto3")
            return

        cfg = appconfig.r2

        # Fetch mediaitem
        with Session(engine) as session:
            item = session.query(Mediaitem).filter(Mediaitem.id == mediaitem_id).first()
            if item is None:
                logger.warning(f"R2 upload: mediaitem {mediaitem_id} not found")
                return
            processed_path = Path(item.processed)
            media_type = item.media_type.value
            ext = processed_path.suffix

        # Create / update CloudUpload row → uploading
        r2_key = f"{cfg.upload_path_prefix}/{media_type}/{mediaitem_id}{ext}"
        public_url = f"{cfg.public_base_url.rstrip('/')}/{r2_key}"

        with Session(engine) as session:
            record = session.query(CloudUpload).filter(CloudUpload.mediaitem_id == mediaitem_id).first()
            if record is None:
                record = CloudUpload(
                    id=uuid.uuid4(),
                    mediaitem_id=mediaitem_id,
                    status="uploading",
                    r2_key=r2_key,
                )
                session.add(record)
            else:
                record.status = "uploading"
                record.r2_key = r2_key
                record.error_message = None
            session.commit()

        # Upload to R2
        try:
            endpoint = f"https://{cfg.account_id}.r2.cloudflarestorage.com"
            s3 = boto3.client(
                "s3",
                endpoint_url=endpoint,
                aws_access_key_id=cfg.access_key_id,
                aws_secret_access_key=cfg.secret_access_key,
                region_name="auto",
            )
            s3.upload_file(
                str(processed_path),
                cfg.bucket_name,
                r2_key,
                ExtraArgs={"ContentType": self._content_type(ext)},
            )
            logger.info(f"R2 upload done: {r2_key} → {public_url}")
        except Exception as exc:
            logger.error(f"R2 upload failed for {mediaitem_id}: {exc}")
            with Session(engine) as session:
                record = session.query(CloudUpload).filter(CloudUpload.mediaitem_id == mediaitem_id).first()
                if record:
                    record.status = "failed"
                    record.error_message = str(exc)
                    session.commit()
            return

        # Apply QR overlay to processed image if enabled — only for static images.
        # Video / animated formats can't be opened by PIL the same way; PIL raises
        # UnidentifiedImageError for .mp4/.webm and stripping animation from .gif
        # would silently break the result. Skip those.
        _OVERLAY_OK_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}
        if cfg.qr_overlay_enabled and processed_path.suffix.lower() not in _OVERLAY_OK_SUFFIXES:
            logger.info(f"QR overlay skipped for {mediaitem_id}: {processed_path.suffix} is not a static image")
        elif cfg.qr_overlay_enabled:
            try:
                _apply_qr_overlay(processed_path, public_url, cfg)
                logger.info(f"QR overlay applied to {processed_path}")

                # Invalidate cache so thumbnails are regenerated with the QR overlay
                with Session(engine) as session:
                    cached = session.query(Cacheditem).filter(Cacheditem.mediaitem_id == mediaitem_id).all()
                    for c in cached:
                        try:
                            Path(c.filepath).unlink(missing_ok=True)
                        except Exception:
                            pass
                        session.delete(c)
                    session.commit()

                # Notify gallery to reload
                from ..services.collection import MediacollectionService
                from ..services.sse import sse_service
                from ..services.sse.sse_ import SseEventDbUpdate
                from ..database.schemas import MediaitemPublic

                with Session(engine) as session:
                    item = session.query(Mediaitem).filter(Mediaitem.id == mediaitem_id).first()
                    if item:
                        sse_service.dispatch_event(SseEventDbUpdate(mediaitem=MediaitemPublic.model_validate(item)))

            except Exception as exc:
                logger.error(f"QR overlay failed for {mediaitem_id}: {exc}")

        # Mark done
        with Session(engine) as session:
            record = session.query(CloudUpload).filter(CloudUpload.mediaitem_id == mediaitem_id).first()
            if record:
                record.status = "done"
                record.public_url = public_url
                session.commit()

        # NOTE: We intentionally do NOT auto-trigger the QR popup after upload completes.
        # The customer should see the QR code only when they explicitly tap the "QR Code"
        # share button in the item presenter — auto-popup was disruptive after capture.
        # Manual triggers from share.py still set_qr_trigger / dispatch SSE as needed.
        logger.info(f"R2 upload complete for {mediaitem_id}; QR auto-trigger suppressed")

    @staticmethod
    def _content_type(ext: str) -> str:
        return {
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".png": "image/png",
            ".gif": "image/gif",
            ".webp": "image/webp",
            ".mp4": "video/mp4",
        }.get(ext.lower(), "application/octet-stream")
