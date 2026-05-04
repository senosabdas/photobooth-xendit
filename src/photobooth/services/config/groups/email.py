"""Email / SMTP configuration for photo sharing."""

from pydantic import BaseModel, ConfigDict, Field

DEFAULT_HTML_TEMPLATE = """<!doctype html>
<html lang="id">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{subject}</title>
</head>
<body style="margin:0;padding:0;background:#0f0a1f;font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background:linear-gradient(135deg,#1a0f3a 0%,#2d1457 50%,#5b1f8c 100%);padding:40px 16px;">
    <tr><td align="center">
      <table role="presentation" width="560" cellpadding="0" cellspacing="0" border="0" style="max-width:560px;background:#ffffff;border-radius:24px;overflow:hidden;box-shadow:0 20px 60px rgba(0,0,0,0.4);">
        <tr><td style="background:linear-gradient(135deg,#7c3aed,#ec4899);padding:36px 32px;text-align:center;">
          <div style="font-size:42px;line-height:1;">📸</div>
          <div style="color:#fff;font-size:22px;font-weight:800;margin-top:14px;letter-spacing:0.3px;">{sender_name}</div>
          <div style="color:rgba(255,255,255,0.85);font-size:14px;margin-top:6px;">Foto kamu sudah siap!</div>
        </td></tr>
        <tr><td style="padding:32px 32px 8px 32px;text-align:center;">
          <p style="margin:0;color:#1f1f33;font-size:16px;line-height:1.6;">
            Halo! Terima kasih sudah main di photobooth kami.
            Ini hasil foto kamu — disimpan baik-baik ya 💜
          </p>
        </td></tr>
        {photo_block}
        {download_block}
        <tr><td style="padding:8px 32px 32px 32px;text-align:center;">
          <p style="margin:0;color:#6b6b85;font-size:13px;line-height:1.6;">
            Tag kami di sosmed kalau upload foto ini ya!<br />
            Sampai jumpa di event berikutnya 🎉
          </p>
        </td></tr>
        <tr><td style="background:#f5f3ff;padding:18px 32px;text-align:center;border-top:1px solid #ede9fe;">
          <div style="color:#7c3aed;font-size:12px;font-weight:600;letter-spacing:0.5px;">{date}</div>
          <div style="color:#a78bfa;font-size:11px;margin-top:4px;">Powered by Photobooth</div>
        </td></tr>
      </table>
    </td></tr>
  </table>
</body>
</html>"""


class GroupEmail(BaseModel):
    """SMTP configuration for sending photos via email."""

    model_config = ConfigDict(title="Email / SMTP Configuration")

    smtp_host: str = Field(
        default="smtp.gmail.com",
        description="SMTP server hostname. Common: smtp.gmail.com, smtp.office365.com, smtp.mail.yahoo.com.",
    )
    smtp_port: int = Field(
        default=587,
        ge=1,
        le=65535,
        description="SMTP server port. 587 for STARTTLS (recommended), 465 for SSL, 25 for unencrypted.",
    )
    smtp_use_tls: bool = Field(
        default=True,
        description="Use STARTTLS encryption (recommended for port 587). Disable for SSL on port 465 — set smtp_use_ssl instead.",
    )
    smtp_use_ssl: bool = Field(
        default=False,
        description="Use SSL/TLS directly (for port 465). If both smtp_use_tls and smtp_use_ssl are False, connection is unencrypted.",
    )
    smtp_username: str = Field(
        default="",
        description="SMTP login username (usually your email address).",
    )
    smtp_password: str = Field(
        default="",
        description="SMTP login password or app password.",
    )
    sender_name: str = Field(
        default="Photobooth",
        description="Display name shown as the sender in the email.",
    )
    sender_email: str = Field(
        default="",
        description="From address. If empty, uses smtp_username.",
    )
    subject: str = Field(
        default="Foto kamu dari Photobooth!",
        description="Email subject line.",
    )
    body_text: str = Field(
        default="Hai! Ini foto kamu dari photobooth. Semoga suka! 📸",
        description="Plain text fallback body. Used when HTML template is disabled, and as text/plain alternative when HTML is enabled.",
    )

    delivery_attach_file: bool = Field(
        default=True,
        description="Attach the photo/video file directly to the email. For large files (over attach_max_size_mb), attach is skipped and the link is used as fallback.",
    )
    delivery_include_link: bool = Field(
        default=False,
        description="Include a download link in the email body. Requires R2 upload to be enabled and configured. Recommended for video/animated files since email size limits are typically 20-25 MB.",
    )
    attach_max_size_mb: int = Field(
        default=15,
        ge=1,
        le=50,
        description="Skip attachment if file is larger than this size (MB). Most providers limit attachments to 20-25 MB.",
    )

    body_html_enabled: bool = Field(
        default=False,
        description="Use HTML template for the email body. When enabled, the HTML template is used as text/html with body_text as fallback for plain-text email clients.",
    )
    body_html: str = Field(
        default=DEFAULT_HTML_TEMPLATE,
        description=(
            "HTML email template. Available placeholders: "
            "{subject}, {sender_name}, {recipient}, {date}, {message} (the body_text), "
            "{photo_block} (auto-rendered photo image or empty), {download_block} (auto-rendered download button or empty), "
            "{photo_url} (R2 link or empty), {photo_filename}."
        ),
    )
