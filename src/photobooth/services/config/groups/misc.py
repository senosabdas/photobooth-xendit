"""
AppConfig class providing central config

"""

from pydantic import BaseModel, ConfigDict, Field


class GroupMisc(BaseModel):
    """
    Quite advanced or experimental, usually not necessary to touch. Can change any time.
    """

    model_config = ConfigDict(title="Miscellaneous Config")

    secret_key: str = Field(
        default="ThisIsTheDefaultSecretWhichShouldBeLongerThan32Chars",
        min_length=8,
        max_length=64,
        description="Secret to encrypt authentication data. If changed, login authorization is invalidated.",
    )

    cmd_shutdown: str = Field(
        default="shutdown now",
        description="Command to shutdown when requested by the app. Change it if you have custom UPS solutions that need to poweroff properly.",
    )

    cmd_reboot: str = Field(
        default="reboot",
        description="Command to reboot when requested by the app. Change it if you have custom UPS solutions that need to poweroff properly.",
    )

    livemode_auto_enabled: bool = Field(
        default=False,
        description="Automatically record a Live Mode video after every photo capture (image, collage, animation). When enabled, users get a video souvenir without any extra trigger.",
    )
    livemode_auto_config_index: int = Field(
        default=0,
        ge=0,
        description="Which Live Mode configuration (by index) to use for the automatic post-capture recording.",
    )

    auto_gif_from_collage: bool = Field(
        default=False,
        description="Automatically generate an animated GIF/WebP from the individual captures after every collage is completed. Output format follows mediaprocessing.fileformat_animations.",
    )
    auto_gif_frame_duration_ms: int = Field(
        default=1500,
        ge=200,
        le=10000,
        description="Duration per frame (ms) in the auto-generated animation from collage captures.",
    )

    event_mode: bool = Field(
        default=False,
        description="Event Mode — bypass all Xendit payment requirements. Users go directly to the photobooth without paying. After each photo session, the screen automatically returns to the capture menu.",
    )
    event_name: str = Field(
        default="",
        description=(
            "Display name of the current event (e.g. 'Wedding Bima & Intan'). Used by Event Mode to "
            "auto-derive a per-event output folder (slugified into output_base_path). Leave empty to "
            "keep the default media/ folder."
        ),
    )
    event_mode_return_delay_seconds: int = Field(
        default=15,
        ge=5,
        le=120,
        description="Seconds to wait on the result screen before auto-returning to the capture menu (Event Mode only).",
    )
    event_mode_idle_timeout_seconds: int = Field(
        default=60,
        ge=0,
        le=600,
        description="Seconds of inactivity (no touch/click/key) before auto-returning to the capture menu in Event Mode. Set to 0 to disable idle reset.",
    )

    output_base_path: str = Field(
        default="",
        description=(
            "Custom folder for all media output (camera originals, unprocessed, processed results). "
            "Leave blank to use the default './media' folder beside the app. "
            "Example: D:\\PhotoboothOutput or /home/pi/photobooth/output. "
            "Sub-folders (camera_original, unprocessed_original, processed_full) are created automatically. "
            "Change takes effect after restart. Existing files in the old folder are not moved."
        ),
    )
