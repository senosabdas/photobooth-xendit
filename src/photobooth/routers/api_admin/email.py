import html as _html
import logging
import re
import smtplib
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, field_validator

from ...appconfig import appconfig

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/email", tags=["admin", "email"])

_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


class TestEmailRequest(BaseModel):
    recipient: str

    @field_validator("recipient")
    @classmethod
    def _check_email(cls, v: str) -> str:
        v = v.strip()
        if not _EMAIL_RE.match(v):
            raise ValueError("Format email tidak valid")
        return v


def _render_test_html(cfg, recipient: str) -> str:
    """Render the configured HTML template with sample placeholders for the test send."""
    sample_photo_url = "https://placehold.co/600x400/7c3aed/ffffff?text=Sample+Photo"
    photo_block = (
        '<tr><td style="padding:24px 32px 8px 32px;text-align:center;">'
        f'<img src="{_html.escape(sample_photo_url)}" alt="Sample" '
        'style="max-width:100%;height:auto;border-radius:14px;border:4px solid #ede9fe;'
        'box-shadow:0 8px 24px rgba(124,58,237,0.2);" />'
        "</td></tr>"
    )
    download_block = (
        '<tr><td style="padding:8px 32px 24px 32px;text-align:center;">'
        f'<a href="{_html.escape(sample_photo_url)}" '
        'style="display:inline-block;background:linear-gradient(135deg,#7c3aed,#ec4899);'
        "color:#fff;text-decoration:none;padding:14px 28px;border-radius:100px;"
        'font-weight:700;font-size:14px;letter-spacing:0.3px;box-shadow:0 6px 16px rgba(124,58,237,0.35);">'
        "⬇️ Download Foto / Video</a></td></tr>"
    )
    try:
        return cfg.body_html.format(
            subject=_html.escape(f"[TEST] {cfg.subject}"),
            sender_name=_html.escape(cfg.sender_name),
            recipient=_html.escape(recipient),
            message=_html.escape(cfg.body_text),
            photo_block=photo_block,
            download_block=download_block,
            photo_url=_html.escape(sample_photo_url),
            photo_filename="sample.jpg",
            date=datetime.now().strftime("%d %B %Y · %H:%M"),
        )
    except (KeyError, IndexError, ValueError) as exc:
        logger.error(f"test email HTML render failed: {exc}")
        return f"<html><body><pre>{_html.escape(cfg.body_text)}</pre></body></html>"


@router.post("/test", status_code=status.HTTP_200_OK)
def api_email_test(payload: TestEmailRequest):
    """Send a small test email to verify SMTP configuration. Renders the HTML template if enabled."""
    cfg = appconfig.email
    sender = cfg.sender_email.strip() or cfg.smtp_username.strip()

    if not cfg.smtp_host or not sender:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="SMTP belum lengkap: pastikan smtp_host dan sender_email/smtp_username terisi.",
        )

    msg = MIMEMultipart("alternative")
    msg["From"] = f"{cfg.sender_name} <{sender}>" if cfg.sender_name else sender
    msg["To"] = payload.recipient
    msg["Subject"] = f"[TEST] {cfg.subject}"

    plain = "Ini email tes dari Photobooth. Jika kamu menerima ini, konfigurasi SMTP berhasil."
    msg.attach(MIMEText(plain, "plain", "utf-8"))

    if cfg.body_html_enabled and (cfg.body_html or "").strip():
        msg.attach(MIMEText(_render_test_html(cfg, payload.recipient), "html", "utf-8"))

    try:
        if cfg.smtp_use_ssl:
            with smtplib.SMTP_SSL(cfg.smtp_host, cfg.smtp_port, timeout=15) as server:
                if cfg.smtp_username:
                    server.login(cfg.smtp_username, cfg.smtp_password)
                server.sendmail(sender, payload.recipient, msg.as_string())
        else:
            with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=15) as server:
                if cfg.smtp_use_tls:
                    server.starttls()
                if cfg.smtp_username:
                    server.login(cfg.smtp_username, cfg.smtp_password)
                server.sendmail(sender, payload.recipient, msg.as_string())
    except smtplib.SMTPAuthenticationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Login SMTP gagal: {exc.smtp_error.decode(errors='replace') if isinstance(exc.smtp_error, bytes) else exc.smtp_error}") from exc
    except smtplib.SMTPException as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"SMTP error: {exc}") from exc
    except OSError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Tidak bisa konek ke {cfg.smtp_host}:{cfg.smtp_port} — {exc}") from exc
    except Exception as exc:
        logger.exception("test email failed")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Gagal kirim test: {exc}") from exc

    return {"sent": True, "recipient": payload.recipient}
