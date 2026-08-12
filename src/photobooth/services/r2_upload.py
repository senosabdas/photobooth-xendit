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


def _apply_qr_overlay(image_path: Path, url: str, cfg, qr_slot: dict | None = None) -> None:
    """Overlay a QR code onto the image file at image_path, saving in-place.

    When qr_slot is provided (pos_x/pos_y/width/height from layout editor), the QR code is
    placed exactly at that position. Otherwise falls back to config corner+size settings.
    """
    with Image.open(image_path) as img:
        orig_mode = img.mode
        base = img.convert("RGBA")

    w, h = base.size

    if qr_slot:
        slot_w = max(1, int(qr_slot.get("width", 100)))
        slot_h = max(1, int(qr_slot.get("height", 100)))
        qr_size = max(40, min(slot_w, slot_h))
        # Center QR within the slot area
        x = int(qr_slot.get("pos_x", 0)) + (slot_w - qr_size) // 2
        y = int(qr_slot.get("pos_y", 0)) + (slot_h - qr_size) // 2
    else:
        shorter = min(w, h)
        qr_size = max(40, int(shorter * cfg.qr_overlay_size_percent / 100))
        margin = cfg.qr_overlay_margin_px
        pos_map = {
            "bottom_right": (w - qr_size - margin, h - qr_size - margin),
            "bottom_left": (margin, h - qr_size - margin),
            "top_right": (w - qr_size - margin, margin),
            "top_left": (margin, margin),
        }
        x, y = pos_map.get(cfg.qr_overlay_position, pos_map["bottom_right"])

    qr_img = _make_qr_image(url, qr_size)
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
        # Serializes rebuild_job_zip per job so concurrent item uploads for the same job
        # don't clobber each other's ZIP or race on the same R2 key.
        self._job_zip_locks: dict[str, threading.Lock] = {}
        self._job_zip_locks_guard = threading.Lock()

    def _job_zip_lock(self, job_identifier) -> threading.Lock:
        key = str(job_identifier)
        with self._job_zip_locks_guard:
            lock = self._job_zip_locks.get(key)
            if lock is None:
                lock = threading.Lock()
                self._job_zip_locks[key] = lock
            return lock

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

    @staticmethod
    def job_zip_r2_key(job_identifier) -> str:
        """Deterministic R2 key for a single job's bundle ZIP — must match the URL baked into QR codes.
        One job = one frame selection: collage + phase1 captures + auto-GIF + live-photo video(s)."""
        prefix = (appconfig.online_gallery.upload_path_prefix or "session-zips").strip("/")
        return f"{prefix}/job_{job_identifier}.zip"

    @staticmethod
    def job_zip_public_url(job_identifier) -> str:
        """Predicted public R2 URL for a job bundle ZIP (the URL the printed QR points to)."""
        base = appconfig.r2.public_base_url.rstrip("/")
        return f"{base}/{R2UploadService.job_zip_r2_key(job_identifier)}"

    def rebuild_job_zip(self, job_identifier) -> None:
        """Build a ZIP of all items in this job (one frame) and upload to R2 under a deterministic key.
        Called after each item upload so the bundle grows as auto-GIF / live-photo video / etc. finish.
        Runs synchronously — wrap in a Thread if you don't want to block the caller."""
        import zipfile

        from .. import TMP_PATH

        # Serialize rebuilds for the same job. The winner runs last and re-queries the DB, so
        # it always bundles the most complete item set — no "smaller bundle overwrites larger".
        with self._job_zip_lock(job_identifier):
            # Unique temp name per rebuild so a concurrent build of a *different* job (or a
            # stale unlink) never truncates the file this call is still writing/uploading.
            tmp_zip = Path(TMP_PATH) / f"job_{job_identifier}_{uuid.uuid4().hex}.zip"
            try:
                items = self._mediacollection_service.list_items_by_job(job_identifier)
                if not items:
                    logger.info(f"job ZIP rebuild skipped: no items for job {job_identifier}")
                    return

                tmp_zip.parent.mkdir(parents=True, exist_ok=True)

                with zipfile.ZipFile(tmp_zip, "w", zipfile.ZIP_DEFLATED) as zf:
                    for item in items:
                        src = Path(item.processed) if item.processed else None
                        if src and src.is_file():
                            zf.write(src, src.name)

                r2_key = self.job_zip_r2_key(job_identifier)
                self.upload_file_sync(tmp_zip, r2_key, content_type="application/zip")
                logger.info(f"job ZIP uploaded: {r2_key} ({len(items)} items, {tmp_zip.stat().st_size} bytes)")
            except Exception as exc:
                logger.error(f"job ZIP rebuild failed for {job_identifier}: {exc}")
            finally:
                try:
                    tmp_zip.unlink(missing_ok=True)
                except Exception:
                    pass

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
            job_identifier = item.job_identifier
            pipeline_config = item.pipeline_config or {}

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

        # Detect phase1 subordinate: image-type capture that's part of a multi-shot
        # job (collage/animation/multicamera). The QR overlay should only appear on
        # the final printed/composed output, not on each individual capture.
        # Checked AFTER upload so all siblings are guaranteed to be in DB by now —
        # the synchronous add_item loop in DbListenter completes before R2 threads
        # finish their network upload step.
        is_subordinate_capture = False
        if media_type == "image" and job_identifier is not None:
            with Session(engine) as session:
                parent_types = {"collage", "animation", "multicamera"}
                siblings = (
                    session.query(Mediaitem)
                    .filter(Mediaitem.job_identifier == job_identifier)
                    .filter(Mediaitem.id != mediaitem_id)
                    .all()
                )
                is_subordinate_capture = any(s.media_type.value in parent_types for s in siblings)

        # QR overlay: find slot_type=='qr' in layout (dummy placeholder baked at render time).
        # When found, always replace the dummy with the real R2 URL QR — no extra setting needed.
        # qr_overlay_enabled is not checked here; placing a QR slot in the layout is the opt-in.
        qr_slot_for_overlay: dict | None = None
        for slot in pipeline_config.get("merge_definition", []):
            if isinstance(slot, dict) and slot.get("slot_type") == "qr":
                qr_slot_for_overlay = slot
                break

        # Two ways to get a QR overlay:
        #   1) a slot_type=='qr' in the layout (placed via layout-editor) → QR sized to that slot;
        #   2) the legacy corner overlay (cfg.qr_overlay_enabled) → QR placed by config corner/size.
        # A layout QR slot takes precedence; otherwise fall back to the corner overlay when enabled.
        want_overlay = qr_slot_for_overlay is not None or cfg.qr_overlay_enabled

        # Decide what URL the QR encodes:
        # - 'session_zip' + job_identifier set: link to the job (single frame) bundle ZIP on R2.
        #   The bundle includes the collage + its phase1 captures + auto-GIF + live-photo videos,
        #   i.e. everything tied to the user's one frame selection (NOT the whole session).
        # - otherwise: link to the single processed file.
        if cfg.qr_link_target == "session_zip" and job_identifier:
            qr_url = R2UploadService.job_zip_public_url(job_identifier)
        elif cfg.qr_link_target == "ar_experience":
            base = cfg.ar_experience_base_url.rstrip("/")
            qr_url = f"{base}/ar/{str(mediaitem_id)}"
        else:
            qr_url = public_url

        _OVERLAY_OK_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}
        if not want_overlay:
            pass  # no QR slot in layout and corner overlay disabled — nothing to do
        elif is_subordinate_capture:
            logger.info(f"QR overlay skipped for {mediaitem_id}: phase1 capture of collage/animation job")
        elif processed_path.suffix.lower() not in _OVERLAY_OK_SUFFIXES:
            logger.info(f"QR overlay skipped for {mediaitem_id}: {processed_path.suffix} is not a static image")
        else:
            try:
                _apply_qr_overlay(processed_path, qr_url, cfg, qr_slot=qr_slot_for_overlay)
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

        # Rebuild the job bundle ZIP on R2 so the QR-linked URL stays in sync as more items
        # (auto-GIF, live-photo video) finish processing for this same job.
        # Runs in a thread so the upload worker exits immediately; failures are logged but non-fatal.
        if cfg.qr_link_target == "session_zip" and job_identifier:
            threading.Thread(target=self.rebuild_job_zip, args=(job_identifier,), daemon=True).start()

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
