"""Xendit payment configuration group."""

from pydantic import BaseModel, Field


class GroupXendit(BaseModel):
    """Xendit paywall configuration."""

    enabled: bool = Field(
        default=False,
        description="Enable Xendit paywall — users must pay before downloading their photo.",
    )
    secret_key: str = Field(
        default="",
        description="Xendit secret API key (starts with xnd_production_ or xnd_development_).",
    )
    webhook_token: str = Field(
        default="",
        description="Xendit webhook verification token from dashboard.",
    )
    invoice_amount: int = Field(
        default=10000,
        description="Price in IDR (smallest currency unit) that user must pay to download.",
    )
    invoice_description: str = Field(
        default="Photobooth Download",
        description="Description shown on Xendit payment page.",
    )
    success_redirect_url: str = Field(
        default="",
        description="URL to redirect user after successful payment. Leave empty to use default.",
    )
    session_payment_enabled: bool = Field(
        default=False,
        description="Enable session paywall — users must pay once to access the photobooth for a limited time.",
    )
    session_duration_minutes: int = Field(
        default=30,
        description="How long (in minutes) a paid session lasts before the user must pay again.",
    )
    qris_webhook_url: str = Field(
        default="",
        description="Public URL for Xendit QRIS webhook callbacks (e.g. https://yourdomain.com/payment/webhook). Required for QRIS session payment.",
    )
