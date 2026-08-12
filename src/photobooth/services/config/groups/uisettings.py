from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, FilePath
from pydantic_extra_types.color import Color

from ..validators import ensure_demoassets


class GroupUiSettings(BaseModel):
    """Personalize the booth's UI."""

    model_config = ConfigDict(title="Personalize the User Interface")

    PRIMARY_COLOR: Color = Field(
        default=Color("#196cb0"),
        description="Primary color (e.g. buttons, title bar).",
    )

    SECONDARY_COLOR: Color = Field(
        default=Color("#4283b8"),
        description="Secondary color (countdown, accents).",
    )

    theme: Literal["system", "light", "dark"] = Field(
        default="system",
        description="Specify the theme for the app. Set to system for automatic switching based on system/browser settings or force the light/dark theme.",
    )

    show_gallery_on_frontpage: bool = Field(
        default=True,
        description="Show button to gallery on frontpage.",
    )
    show_admin_on_frontpage: bool = Field(
        default=True,
        description="Show button to admin center, usually only during setup.",
    )
    admin_button_invisible: bool = Field(
        default=False,
        description="If button is shown, it can still be rendered invisible. If enabled, the button is 100% transparent and 5 clicks each within 500ms are required to access the admin login.",
    )

    show_frontpage_timeout: int = Field(
        default=5,
        ge=1,
        description="Idle timeout in minutes after which the app switches to the frontpage again.",
    )
    enable_automatic_slideshow: bool = Field(
        default=True,
        description="Enable a random slideshow after some time without any user interaction.",
    )
    show_automatic_slideshow_timeout: int = Field(
        default=300,
        ge=30,
        description="Timeout in seconds after which the slideshow starts.",
    )

    enable_livestream_when_idle: bool = Field(
        default=True,
        description="When idle, the cameras livestream is displayed permanently.",
    )
    enable_livestream_when_active: bool = Field(
        default=True,
        description="When countdown or capture is active, the cameras livestream is displayed.",
    )
    livestream_mirror_effect: bool = Field(
        default=True,
        description="Flip livestream horizontally to create a mirror effect feeling more natural to users.",
    )
    livestream_blurredbackground: bool = Field(
        default=True,
        description="Display the livestream blurred in the background of the actual livestream covering the full screen. This might look nice if the livestream resolution does not match the screen's aspect ratio. Check cpu usage on low power devices.",
    )
    livestream_blurredbackground_high_framerate: bool = Field(
        default=False,
        description="To save CPU, the blurred refreshs only every 300ms/3.3fps. If the app runs on a beefy computer, you can enable the higher framerate refreshing every 50ms/20fps.",
        json_schema_extra={"computeIntense": True},
    )
    enable_livestream_frameoverlay: bool = Field(
        default=True,
        description="Enable to overlay livestream_frameoverlay_image the livestream.",
    )
    livestream_frameoverlay_image: Annotated[FilePath | None, BeforeValidator(ensure_demoassets)] = Field(
        default=Path("userdata/demoassets/frames/frame_image_photobooth-app.png"),
        description="When enabled, the frame is overlayed the livestream. This image is not used in the postprocessing. If mirroreffect is on, it will also be mirrored. Text in the frame appears in the wrong direction but the final image is correct.",
        json_schema_extra={"list_api": "/api/admin/enumerate/userfiles"},
    )
    livestream_frameoverlay_mirror_effect: bool = Field(
        default=False,
        description="Flip the frame overlaid horizontally to create a mirror effect. Useful to flip also if video is flipped when people shall align to the frame. If there is text in the frame it's also mirrored.",
    )
    livestream_start_overlay_use_slot0_camera: bool = Field(
        default=True,
        description="On the 'Mulai Sekarang' (start capture) overlay shown after picking a frame, the live preview switches to the camera assigned to the first slot of the layout (via camera_slot_per_capture). Useful for multi-angle / multi-camera setups so users see exactly which camera will shoot the first photo. Falls back to default camera when the layout does not specify a per-slot camera.",
    )

    FRONTPAGE_TEXT: str = Field(
        default='<div class="fixed-center text-h2 text-weight-bold text-center text-white" style="text-shadow: 4px 4px 4px #666;">Hey!<br>Let\'s take some pictures! <br>📷</div>',
        description="Text/HTML displayed on frontpage.",
    )

    TAKEPIC_MSG_TIME: float = Field(
        default=0.5,
        description="Offset in seconds, the smile-icon shall be shown.",
    )
    TAKEPIC_MSG_TEXT: str = Field(
        default="😃",
        description="Message to display at the end of the capture countdown.",
    )

    AUTOCLOSE_NEW_ITEM_ARRIVED: int = Field(
        default=30,
        description="Timeout in seconds a new item popup closes automatically.",
    )

    GALLERY_EMPTY_MSG: str = Field(
        default='<div class="fixed-center text-h2 text-weight-bold text-center text-white" style="text-shadow: 4px 4px 4px #666;">Empty, Zero, Nada! 🤷‍♂️<br>Let\'s take some pictures! <br>📷💕</div>',
        description="Message displayed if gallery is empty.",
    )
    gallery_show_qrcode: bool = Field(
        default=True,
        description="Show QR code in gallery. If shareservice is enabled the URL is automatically generated, if not go to share config and provide URL.",
    )
    qrcode_text_above: str = Field(
        default="👋 Download your photo!",
        description="Display text above the QR code.",
    )
    qrcode_text_below: str = Field(
        default="Scan above code with your phone.",
        description="Display text below the QR code.",
    )
    qrcode_link_codes: bool = Field(
        default=False,
        description="Clickable link is added to the QR code itself. This can be helpful for testing but should be disabled on a production system to avoid users escape out of the app.",
    )

    gallery_show_filter: bool = Field(
        default=True,
        description="Show filter provided by plugins. Pilgram2 filter are included in the app. See documentation to extend and build your own plugin.",
    )
    gallery_show_download: bool = Field(
        default=True,
        description="Show a download button in gallery.",
    )
    gallery_show_delete: bool = Field(
        default=True,
        description="Show a delete button in gallery.",
    )
    gallery_show_shareprint: bool = Field(
        default=True,
        description="Show the share/print buttons in gallery.",
    )

    # ── Feature visibility ──────────────────────────────────────────────────
    show_action_image: bool = Field(
        default=True,
        description="Show Image capture button(s) in the photobooth UI.",
    )
    show_action_collage: bool = Field(
        default=True,
        description="Show Collage capture button(s) in the photobooth UI.",
    )
    show_action_animation: bool = Field(
        default=True,
        description="Show Animation / GIF capture button(s) in the photobooth UI.",
    )
    show_action_video: bool = Field(
        default=True,
        description="Show Video capture button(s) in the photobooth UI (Boomerang, Flipbook, etc.).",
    )
    show_action_multicamera: bool = Field(
        default=True,
        description="Show Wigglegram (multi-camera) capture button(s) in the photobooth UI.",
    )
    show_action_livemode: bool = Field(
        default=True,
        description="Show Live Video capture button(s) in the photobooth UI.",
    )
    show_action_multiangle: bool = Field(
        default=True,
        description="Show Multi-Angle capture button in the photobooth UI. Multi-angle uses the same layout as collage but assigns different cameras per slot via the layout editor's camera picker.",
    )

    # ── Button icon / label customization ──────────────────────────────────────
    action_icon_image: str = Field(default="📷", description="Icon/emoji for the Image capture button.")
    action_label_image: str = Field(default="Image", description="Display name for the Image capture button.")

    action_icon_collage: str = Field(default="🗂️", description="Icon/emoji for the Collage capture button.")
    action_label_collage: str = Field(default="Collage", description="Display name for the Collage capture button.")

    action_icon_animation: str = Field(default="🎞️", description="Icon/emoji for the Animation/GIF capture button.")
    action_label_animation: str = Field(default="Animation", description="Display name for the Animation/GIF capture button.")

    action_icon_video: str = Field(default="🎬", description="Icon/emoji for the Video capture button (Boomerang, Flipbook, etc.).")
    action_label_video: str = Field(default="Video", description="Display name for the Video capture button.")

    action_icon_multicamera: str = Field(default="👁️", description="Icon/emoji for the Wigglegram (multi-camera) capture button.")
    action_label_multicamera: str = Field(default="Wigglegram", description="Display name for the Wigglegram capture button.")

    action_icon_livemode: str = Field(default="📹", description="Icon/emoji for the Live Video capture button.")
    action_label_livemode: str = Field(default="Live Video", description="Display name for the Live Video capture button.")

    action_icon_ai: str = Field(default="🤖", description="Icon/emoji for the AI Generator capture button.")
    action_label_ai: str = Field(default="AI", description="Display name for the AI Generator capture button.")

    # ── Flipbook button ─────────────────────────────────────────────────────────
    show_action_flipbook: bool = Field(default=True, description="Show Flipbook capture button in the photobooth UI.")
    action_icon_flipbook: str = Field(default="📖", description="Icon/emoji for the Flipbook capture button.")
    action_label_flipbook: str = Field(default="Flipbook", description="Display name for the Flipbook capture button.")

    # ── Custom image icons (path to JPG/PNG, overrides emoji icon) ────────────
    action_icon_image_image: str = Field(default="", description="Custom image path for Image button icon (overrides emoji).")
    action_icon_image_collage: str = Field(default="", description="Custom image path for Collage button icon.")
    action_icon_image_animation: str = Field(default="", description="Custom image path for Animation button icon.")
    action_icon_image_video: str = Field(default="", description="Custom image path for Video/Boomerang button icon.")
    action_icon_image_flipbook: str = Field(default="", description="Custom image path for Flipbook button icon.")
    action_icon_image_multicamera: str = Field(default="", description="Custom image path for Wigglegram button icon.")
    action_icon_image_livemode: str = Field(default="", description="Custom image path for Live Video button icon.")
    action_icon_image_ai: str = Field(default="", description="Custom image path for AI Generator button icon.")

    # ── Fixed feature card backgrounds (Flipbook, AI — always shown on select page) ──
    flipbook_card_bg: str = Field(default="", description="Custom background image for the Flipbook card on the selection screen.")
    ai_card_bg: str = Field(default="", description="Custom background image for the AI card on the selection screen.")

    # ── Learn overlay left-panel media (image or video) ──────────────────────
    flipbook_learn_media: str = Field(default="", description="Image/video shown in the left panel of the Flipbook learn overlay.")
    ai_learn_media: str = Field(default="", description="Image/video shown in the left panel of the AI learn overlay.")

    # ── Button display order ──────────────────────────────────────────────────
    action_button_order: list[str] = Field(
        default=["image", "collage", "animation", "video", "flipbook", "multicamera", "livemode", "ai"],
        description="Order of action buttons displayed in the photobooth UI.",
    )
