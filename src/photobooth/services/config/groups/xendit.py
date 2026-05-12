"""Xendit payment configuration group."""

from pydantic import BaseModel, Field


class TutorialStep(BaseModel):
    """A single step shown in the 'Lihat tutorial' overlay."""

    title: str = Field(default="", description="Short step title, e.g. 'Pilih gaya & pose'.")
    text: str = Field(default="", description="Body text describing the step.")


class PaymentFeature(BaseModel):
    """A selectable duration/package on the duration selection page."""

    id: str = Field(default="")
    name: str = Field(default="")
    price: int = Field(default=10000, description="Price in IDR.")
    icon: str = Field(default="⏱️")
    description: str = Field(default="")
    duration_minutes: int = Field(
        default=0,
        ge=0,
        description="Session duration in minutes for this package. 0 = use global session_duration_minutes setting.",
    )
    learn_page: str = Field(
        default="",
        description="If set, clicking this feature opens a dedicated learn/preview page before payment. Values: 'flipbook', 'hologram'. Empty = show QR inline on select page.",
    )
    duration_unit_minutes: int = Field(
        default=0,
        ge=0,
        description="If > 0, enables per-unit pricing. Users select how many units to buy. Price = price × quantity. Duration = duration_unit_minutes × quantity. E.g. set to 2 for per-2-minute pricing.",
    )
    enabled: bool = Field(
        default=True,
        description="If False, this card is hidden on the selection screen.",
    )
    card_bg_image: str = Field(
        default="",
        description="Custom background image path for this feature card on the selection screen (e.g. userdata/frames/my-card.jpg).",
    )
    learn_media_path: str = Field(
        default="",
        description="Image or video path shown in the left panel of the learn/tutorial overlay for this feature (e.g. userdata/frames/demo.mp4).",
    )
    tutorial_eyebrow: str = Field(
        default="",
        description="Optional badge text shown above the title in the tutorial overlay (e.g. 'Mode Foto'). Empty = use default.",
    )
    tutorial_steps: list[TutorialStep] = Field(
        default=[],
        description="Custom 'Cara Kerja' steps shown after clicking 'Lihat tutorial'. Empty list = fall back to built-in defaults for this feature id.",
    )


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
    dev_bypass_payment: bool = Field(
        default=False,
        description="Enable dev bypass — skip QRIS payment and grant a session instantly. Only for development/testing.",
    )
    print_payment_enabled: bool = Field(
        default=False,
        description="Require QRIS payment before printing. If enabled, Print Copies button will show price and QRIS QR before the print job runs.",
    )
    print_price_per_copy: int = Field(
        default=5000,
        description="Price per print copy in IDR (e.g. 5000 = Rp 5.000).",
    )
    payment_unit_minutes: int = Field(
        default=0,
        ge=0,
        description="Enable per-time-unit pricing on the select page. If > 0, a +/− duration picker is shown. E.g. 5 = Rp X per 5 minutes. 0 = use fixed invoice_amount instead.",
    )
    payment_unit_price: int = Field(
        default=0,
        ge=0,
        description="Price per time unit in IDR. Used together with payment_unit_minutes. E.g. 500 = Rp 500 per unit.",
    )
    features: list[PaymentFeature] = Field(
        default=[
            PaymentFeature(id="30min", name="30 Menit", price=30000, icon="⏱️", description="Akses photobooth 30 menit", duration_minutes=30),
            PaymentFeature(id="60min", name="60 Menit", price=50000, icon="🕐", description="Akses photobooth 1 jam", duration_minutes=60),
            PaymentFeature(id="90min", name="90 Menit", price=70000, icon="🕑", description="Akses photobooth 1,5 jam", duration_minutes=90),
        ],
        description="Daftar pilihan mode yang ditampilkan di halaman pilihan (strip, 4r, dll). Hanya untuk tutorial/preview — pembayaran dikontrol oleh payment_unit_price/payment_unit_minutes atau invoice_amount.",
    )
