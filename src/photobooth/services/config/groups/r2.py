"""Cloudflare R2 storage configuration group."""

from typing import Literal

from pydantic import BaseModel, Field


class GroupR2(BaseModel):
    """Cloudflare R2 storage for softcopy upload and QR code access."""

    enabled: bool = Field(
        default=False,
        description="Enable Cloudflare R2 upload — photos are uploaded after processing and a QR code is generated for download.",
    )
    account_id: str = Field(default="", description="Cloudflare Account ID.")
    access_key_id: str = Field(default="", description="R2 API token Access Key ID.")
    secret_access_key: str = Field(default="", description="R2 API token Secret Access Key.")
    bucket_name: str = Field(default="", description="R2 bucket name.")
    public_base_url: str = Field(
        default="",
        description="Public URL prefix for the bucket, e.g. https://pub-xxxx.r2.dev or https://cdn.example.com. No trailing slash.",
    )
    upload_path_prefix: str = Field(
        default="photobooth",
        description="Key prefix inside the bucket, e.g. 'photobooth'. No leading/trailing slash.",
    )
    qr_overlay_enabled: bool = Field(
        default=False,
        description="Embed the download QR code onto the processed photo before printing.",
    )
    qr_link_target: Literal["single", "session_zip", "ar_experience"] = Field(
        default="single",
        description=(
            "What the QR code links to: 'single' = the single processed file (direct download), "
            "'session_zip' = ZIP of all items from the session (frame, video, gif, original photos), "
            "'ar_experience' = AR live-photo page where the printed photo comes alive via camera overlay."
        ),
    )
    ar_experience_base_url: str = Field(
        default="",
        description=(
            "Base URL for the AR experience page, e.g. 'https://photobooth.example.com'. "
            "Only used when qr_link_target is 'ar_experience'. No trailing slash."
        ),
    )
    qr_overlay_position: Literal["bottom_right", "bottom_left", "top_right", "top_left"] = Field(
        default="bottom_right",
        description="Corner where the QR code overlay is placed.",
    )
    qr_overlay_size_percent: int = Field(
        default=12,
        ge=5,
        le=30,
        description="QR code width as percentage of the shorter image dimension.",
    )
    qr_overlay_margin_px: int = Field(
        default=24,
        ge=0,
        le=300,
        description="Margin from the image edge in pixels.",
    )
