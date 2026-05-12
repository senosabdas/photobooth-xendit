"""Session gallery — ZIP download, share link, and email delivery for a session's photos."""

import base64
import io
import logging
import re
import smtplib
import uuid
import zipfile
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

import qrcode
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel

from ... import TMP_PATH
from ...appconfig import appconfig
from ...container import container
from ...services.session_service import session_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/session-gallery", tags=["session-gallery"])

_DOWNLOAD_ID_RE = re.compile(r"^[0-9a-f]{32}$")


class EmailRequest(BaseModel):
    session_token: str
    email: str


class ShareLinkRequest(BaseModel):
    session_token: str


def _zip_path_for(download_id: str) -> Path:
    return Path(TMP_PATH) / f"session_{download_id}.zip"


def _build_zip(session_token: str) -> tuple[Path, str, int]:
    items = container.mediacollection_service.list_items_by_session(session_token)
    if not items:
        raise ValueError("no media items found for this session")

    download_id = uuid.uuid4().hex
    zip_path = _zip_path_for(download_id)
    zip_path.parent.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for item in items:
            src = item.processed
            if src and src.is_file():
                zf.write(src, src.name)

    logger.info(f"built session ZIP {zip_path} ({len(items)} items)")
    return zip_path, download_id, len(items)


def _make_download_link(zip_path: Path, download_id: str, request: Request) -> tuple[str, str]:
    """Return (download_url, source). Tries R2 first if online_gallery enabled, falls back to local URL.
    source is 'r2' or 'local'."""
    og = appconfig.online_gallery
    if og.enabled:
        try:
            r2_key = f"{og.upload_path_prefix.strip('/')}/session_{download_id}.zip"
            r2_url = container.r2_upload_service.upload_file_sync(
                zip_path, r2_key, content_type="application/zip"
            )
            if not og.keep_local_after_upload:
                try:
                    zip_path.unlink(missing_ok=True)
                    logger.info(f"deleted local ZIP after R2 upload: {zip_path}")
                except Exception as exc:
                    logger.warning(f"failed to delete local ZIP {zip_path} after R2 upload: {exc}")
            return r2_url, "r2"
        except Exception as exc:
            logger.error(f"R2 upload failed for session ZIP: {exc}")
            if not og.fallback_to_local:
                raise
            logger.info("falling back to local download URL")

    base_url = str(request.base_url).rstrip("/")
    return f"{base_url}/api/session-gallery/download/{download_id}", "local"


@router.post("/email")
async def send_session_email(body: EmailRequest, request: Request):
    if not session_service.is_valid(body.session_token):
        raise HTTPException(status_code=401, detail="session expired or invalid")

    cfg = appconfig.email
    if not cfg.smtp_username or not cfg.smtp_host:
        raise HTTPException(status_code=503, detail="email not configured")

    try:
        zip_path, download_id, _ = _build_zip(body.session_token)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    try:
        download_link, source = _make_download_link(zip_path, download_id, request)
    except Exception as exc:
        logger.exception(exc)
        raise HTTPException(status_code=500, detail=f"failed to upload zip: {exc}") from exc

    link_note = (
        "Link permanen — bisa kamu download kapan saja."
        if source == "r2"
        else "Link hanya aktif selama server photobooth menyala."
    )

    sender = cfg.sender_email or cfg.smtp_username
    msg = MIMEMultipart("alternative")
    msg["Subject"] = cfg.subject
    msg["From"] = f"{cfg.sender_name} <{sender}>"
    msg["To"] = body.email

    plain = (
        f"{cfg.body_text}\n\n"
        f"Download semua foto sesi kamu di sini:\n{download_link}\n\n"
        f"{link_note}"
    )
    html = f"""<!doctype html>
<html>
<body style="font-family:sans-serif;background:#0f0a1f;color:#fff;padding:32px;">
  <div style="max-width:480px;margin:0 auto;background:#1a1030;border-radius:16px;padding:32px;text-align:center;">
    <div style="font-size:40px;">📸</div>
    <h2 style="color:#a78bfa;">{cfg.sender_name}</h2>
    <p style="color:rgba(255,255,255,0.75);">Foto sesi kamu sudah siap! Klik tombol di bawah untuk mengunduh semua foto dalam satu file ZIP.</p>
    <a href="{download_link}" style="display:inline-block;margin:20px 0;padding:14px 28px;background:linear-gradient(135deg,#7c3aed,#2563eb);color:#fff;border-radius:12px;font-weight:700;text-decoration:none;font-size:15px;">⬇ Download Semua Foto</a>
    <p style="color:rgba(255,255,255,0.4);font-size:12px;">{link_note}</p>
  </div>
</body>
</html>"""

    msg.attach(MIMEText(plain, "plain"))
    msg.attach(MIMEText(html, "html"))

    try:
        if cfg.smtp_use_ssl:
            with smtplib.SMTP_SSL(cfg.smtp_host, cfg.smtp_port) as s:
                s.login(cfg.smtp_username, cfg.smtp_password)
                s.sendmail(sender, body.email, msg.as_string())
        else:
            with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port) as s:
                if cfg.smtp_use_tls:
                    s.starttls()
                s.login(cfg.smtp_username, cfg.smtp_password)
                s.sendmail(sender, body.email, msg.as_string())
    except Exception as exc:
        logger.exception(exc)
        raise HTTPException(status_code=500, detail=f"failed to send email: {exc}") from exc

    return {"ok": True, "download_id": download_id, "source": source}


@router.post("/share-link")
def create_share_link(body: ShareLinkRequest, request: Request):
    """Build ZIP and return a download URL + QR image for sharing."""
    if not session_service.is_valid(body.session_token):
        raise HTTPException(status_code=401, detail="session expired or invalid")

    try:
        zip_path, download_id, item_count = _build_zip(body.session_token)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    try:
        download_url, source = _make_download_link(zip_path, download_id, request)
    except Exception as exc:
        logger.exception(exc)
        raise HTTPException(status_code=500, detail=f"failed to upload zip: {exc}") from exc

    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=3)
    qr.add_data(download_url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    qr_data_url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()

    return {
        "download_url": download_url,
        "qr_image": qr_data_url,
        "download_id": download_id,
        "item_count": item_count,
        "source": source,
    }


@router.get("/download/{download_id}")
def download_session_zip(download_id: str):
    if not _DOWNLOAD_ID_RE.match(download_id):
        raise HTTPException(status_code=400, detail="invalid download id")
    zip_path = _zip_path_for(download_id)
    if not zip_path.is_file():
        logger.warning(f"download_session_zip: not found {zip_path}")
        raise HTTPException(status_code=404, detail="download not found — file may have been cleaned up")
    return FileResponse(zip_path, media_type="application/zip", filename="foto-sesi.zip")
