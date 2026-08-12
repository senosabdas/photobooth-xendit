from pathlib import Path
from typing import Annotated, Generic, TypeVar

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, FilePath, NonNegativeInt
from pydantic_extra_types.color import Color

from ..models.models import AnimationMergeDefinition, CollageMergeDefinition, PluginFilters, TextsConfig
from ..models.trigger import GpioTrigger, KeyboardTrigger, Trigger, UiTrigger
from ..validators import ensure_demoassets


class SingleImageJobControl(BaseModel):
    """Configure job control affecting the procedure."""

    model_config = ConfigDict(title="Job control for single captures")

    countdown_capture: float = Field(
        default=2.0,
        multiple_of=0.1,
        ge=0,
        le=20,
        description="Countdown in seconds, when user starts a capture process.",
    )


class MultiImageJobControl(BaseModel):
    """Configure job control affecting the procedure."""

    model_config = ConfigDict(title="Job control for multiple captures")

    countdown_capture: float = Field(
        default=2.0,
        multiple_of=0.1,
        ge=0,
        le=20,
        description="Countdown in seconds, when user starts a capture process. Applied to every capture (first AND following) — the longer of this and countdown_capture_second_following is used for all captures so each slot has the same countdown / live-recording length.",
    )
    countdown_capture_second_following: float = Field(
        default=1.0,
        multiple_of=0.1,
        ge=0,
        le=20,
        description="DEPRECATED: kept for backwards compatibility. The countdown is now uniform across all captures (max of this and countdown_capture is used). Set this equal to countdown_capture or just leave default.",
    )

    ask_approval_each_capture: bool = Field(
        default=False,
        description="Stop after every capture to ask user if he would like to continue or redo the capture. If disabled captures are granted as approved always.",
    )
    approve_autoconfirm_timeout: float = Field(
        default=15.0,
        description="If user is required to approve collage captures, after this timeout, the job continues and user confirmation is assumed.",
    )

    show_individual_captures_in_gallery: bool = Field(
        default=False,
        description="Show individual captures in the gallery. Hidden captures are still stored in the data folder. (Note: changing this setting will not change visibility of already captured images).",
    )


class VideoJobControl(BaseModel):
    """Configure job control affecting the procedure."""

    model_config = ConfigDict(title="Job control for video captures")

    countdown_capture: float = Field(
        default=2.0,
        multiple_of=0.1,
        ge=0,
        le=20,
        description="Countdown in seconds, when user starts a capture process.",
    )


class MulticameraJobControl(BaseModel):
    """Configure job control affecting the procedure."""

    model_config = ConfigDict(title="Job control for wigglegram-multicamera captures")

    countdown_capture: float = Field(
        default=2.0,
        multiple_of=0.1,
        ge=0,
        le=20,
        description="Countdown in seconds, when user starts a capture process.",
    )

    show_individual_captures_in_gallery: bool = Field(
        default=False,
        description="Show individual captures in the gallery. Hidden captures are still stored in the data folder. (Note: changing this setting will not change visibility of already captured images).",
    )


class SingleImageProcessing(BaseModel):
    """Configure stages how to process images after capture."""

    model_config = ConfigDict(title="Single captures processing after capture")

    remove_background: bool = Field(
        json_schema_extra={"computeIntense": True},
        default=False,
        description="Use AI to remove the background from the captured image. Results may vary. There are different models available in the mediaprocessing section.",
    )

    fill_background_enable: bool = Field(
        default=False,
        description="Apply solid color background to captured image (useful only if image is extended or background removed)",
    )
    fill_background_color: Color = Field(
        default=Color("#2D68C4"),
        description="Solid color used to fill background.",
    )
    img_background_enable: bool = Field(
        default=False,
        description="Add image from file to background (useful only if image is extended or background removed)",
    )
    img_background_file: Annotated[FilePath | None, BeforeValidator(ensure_demoassets)] = Field(
        default=None,
        description="Image file to use as background filling transparent area. File needs to be located in working directory/userdata/*",
        json_schema_extra={"list_api": "/api/admin/enumerate/userfiles"},
    )

    image_filter: PluginFilters = Field(default=PluginFilters("original"))

    img_frame_enable: bool = Field(
        default=False,
        description="Mount captured image to frame.",
    )
    img_frame_file: Annotated[FilePath | None, BeforeValidator(ensure_demoassets)] = Field(
        default=None,
        description="Image file to which the captured image is mounted to. Frame determines the output image size! Photos are visible through transparant parts. Image needs to be transparent (PNG). File needs to be located in userdata/*",
        json_schema_extra={"list_api": "/api/admin/enumerate/userfiles"},
    )
    texts_enable: bool = Field(
        default=False,
        description="General enable apply texts below.",
    )
    texts: list[TextsConfig] = Field(
        default=[],
        description="Text to overlay on images after capture. Pos_x/Pos_y measure in pixel starting 0/0 at top-left in image. Font to use in text stages. File needs to be located in working directory/userdata/*",
    )


class CollageProcessing(BaseModel):
    """Configure stages how to process collage after capture."""

    model_config = ConfigDict(title="Collage processing")

    ## phase 1 per capture application on collage also. settings taken from PipelineImage if needed

    capture_remove_background: bool = Field(
        json_schema_extra={"computeIntense": True},
        default=False,
        description="Use AI to remove the background from the captured image. Results may vary. There are different models available in the mediaprocessing section.",
    )

    capture_fill_background_enable: bool = Field(
        default=False,
        description="Apply solid color background to captured image (useful only if image is extended or background removed)",
    )
    capture_fill_background_color: Color = Field(
        default=Color("#2D68C4"),
        description="Solid color used to fill background.",
    )
    capture_img_background_enable: bool = Field(
        default=False,
        description="Add image from file to background (useful only if image is extended or background removed)",
    )
    capture_img_background_file: Annotated[FilePath | None, BeforeValidator(ensure_demoassets)] = Field(
        default=None,
        description="Image file to use as background filling transparent area. File needs to be located in working directory/userdata/*",
        json_schema_extra={"list_api": "/api/admin/enumerate/userfiles"},
    )

    ## phase 2 per collage settings.

    canvas_width: int = Field(
        default=1920,
        description="Width (X) in pixel of collage image. The higher the better the quality but also longer time to process. All processes keep aspect ratio.",
    )
    canvas_height: int = Field(
        default=1280,
        description="Height (Y) in pixel of collage image. The higher the better the quality but also longer time to process. All processes keep aspect ratio.",
    )
    merge_definition: list[CollageMergeDefinition] = Field(
        description="How to arrange single images in the collage. Pos_x/Pos_y measure in pixel starting 0/0 at top-left in image. Width/Height in pixels. Aspect ratio is kept always. Predefined image files are used instead a camera capture. File needs to be located in working directory/userdata/*",
    )
    canvas_fill_background_enable: bool = Field(
        default=False,
        description="Apply solid color background to collage",
    )
    canvas_fill_background_color: Color = Field(
        default=Color("#2e6f40"),
        description="Solid color used to fill background.",
    )
    canvas_img_background_enable: bool = Field(
        default=False,
        description="Add image from file to background.",
    )
    canvas_img_background_file: Annotated[FilePath | None, BeforeValidator(ensure_demoassets)] = Field(
        default=None,
        description="Image file to use as background filling transparent area. File needs to be located in userdata/*",
        json_schema_extra={"list_api": "/api/admin/enumerate/userfiles"},
    )
    canvas_img_front_enable: bool = Field(
        default=False,
        description="Overlay image on canvas image.",
    )
    canvas_img_front_file: Annotated[FilePath | None, BeforeValidator(ensure_demoassets)] = Field(
        default=None,
        description="Image file to paste on top over photos and backgrounds. Photos are visible only through transparant parts. Image needs to be transparent (PNG). File needs to be located in working directory/userdata/*",
        json_schema_extra={"list_api": "/api/admin/enumerate/userfiles"},
    )
    canvas_img_front_z: int = Field(
        default=-1,
        description="Z-order of the frame overlay relative to other layers. QR slots with pos_z > this value render on top of the frame; those with pos_z <= this value render below.",
    )
    canvas_texts_enable: bool = Field(
        default=False,
        description="General enable apply texts below.",
    )
    canvas_texts: list[TextsConfig] = Field(
        default=[],
        description="Text to overlay on final collage. Pos_x/Pos_y measure in pixel starting 0/0 at top-left in image. Font to use in text stages. File needs to be located in working directory/userdata/*",
    )

    camera_slot_per_capture: list[int] = Field(
        default=[],
        description="Per-capture camera backend index. Index 0 = first capture, index 1 = second capture, etc. Example: [0, 1] means capture 1 uses backend 0 and capture 2 uses backend 1. Empty list means all captures use the default stills backend.",
    )

    printer_name: str = Field(
        default="",
        description="Per-layout printer override. Leave blank to use the global printer setting.",
        json_schema_extra={"list_api": "/api/admin/enumerate/printers"},
    )
    print_copies: int = Field(
        default=1,
        ge=1,
        le=99,
        description="Number of copies to print for this layout.",
    )


class SuperzoomProcessing(BaseModel):
    """Configure superzoom: wide + tele capture → animated MP4 zoom-in effect."""

    model_config = ConfigDict(title="Superzoom processing configuration")

    canvas_width: int = Field(default=1920, description="Output video width in pixels.")
    canvas_height: int = Field(default=1080, description="Output video height in pixels.")
    camera_slot_per_capture: list[int] = Field(
        default=[0, 1],
        description="Camera backend index per capture. Index 0 = wide (cam0), index 1 = tele (cam1).",
    )
    zoom_factor: float = Field(
        default=2.0,
        ge=1.0,
        description="Zoom magnification factor. tele FOV = 1/zoom_factor of wide. e.g. 2.0 = 2x tele.",
    )
    focus_x: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Horizontal center of tele frame within wide image (0.0=left, 1.0=right, 0.5=center).",
    )
    focus_y: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Vertical center of tele frame within wide image (0.0=top, 1.0=bottom, 0.5=center).",
    )
    hold_duration_ms: int = Field(default=1000, ge=0, description="Hold duration for first/last frames in milliseconds.")
    zoom_duration_ms: int = Field(default=1500, ge=100, description="Zoom animation duration in milliseconds.")
    fps: int = Field(default=30, ge=1, le=60, description="Output video frames per second.")
    dissolve_start: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Fraction of zoom progress at which the original tele photo starts fading in (0=immediately, 0.5=halfway, 1=no fade).",
    )
    bounce: bool = Field(
        default=False,
        description="If True, zoom in then zoom back out to wide (boomerang). Sequence: hold → zoom_in → hold → zoom_out → hold.",
    )
    start_from_tele: bool = Field(
        default=False,
        description="If True, animation starts from tele (zoomed-in) view and zooms OUT to wide. Default: start wide, zoom in.",
    )
    output_crop_enabled: bool = Field(
        default=False,
        description="If True, use dual output crops that interpolate from wide_crop (first frame) to tele_crop (last frame).",
    )
    wide_crop_x: int = Field(default=0, ge=0, description="Left edge of wide-frame output viewport in canvas pixels.")
    wide_crop_y: int = Field(default=0, ge=0, description="Top edge of wide-frame output viewport in canvas pixels.")
    wide_crop_w: int = Field(default=1920, ge=1, description="Width of wide-frame output viewport in pixels.")
    wide_crop_h: int = Field(default=1080, ge=1, description="Height of wide-frame output viewport in pixels.")
    tele_crop_x: int = Field(default=480, ge=0, description="Left edge of tele-frame output viewport in canvas pixels.")
    tele_crop_y: int = Field(default=270, ge=0, description="Top edge of tele-frame output viewport in canvas pixels.")
    tele_crop_w: int = Field(default=960, ge=1, description="Width of tele-frame output viewport in pixels.")
    tele_crop_h: int = Field(default=540, ge=1, description="Height of tele-frame output viewport in pixels.")


class AnimationProcessing(BaseModel):
    """Configure stages how to process collage after capture."""

    model_config = ConfigDict(title="Process animated images processing after capture")

    ## phase 2 per collage settings.

    canvas_width: int = Field(
        default=1500,
        description="Width (X) in pixel for the resulting animated image. The higher the better the quality but also longer time to process. All processes keep aspect ratio.",
    )
    canvas_height: int = Field(
        default=900,
        description="Height (Y) in pixel for the resulting animated image. The higher the better the quality but also longer time to process. All processes keep aspect ratio.",
    )
    merge_definition: list[AnimationMergeDefinition] = Field(
        default=[],
        description="Sequence captures and predefined images to line up in the resulting animated image. Predefined images are used instead a camera capture. File needs to be located in working directory/userdata/*",
    )


class VideoProcessing(BaseModel):
    """Configure stages how to process collage after capture."""

    model_config = ConfigDict(title="Video Processing")

    video_duration: int = Field(
        default=5,
        description="Maximum duration of the video. Users can stop earlier or capture is automatically stopped after set time.",
    )
    boomerang: bool = Field(
        default=False,
        description="Create boomerang videos, the video is replayed reverse automatically.",
    )
    boomerang_speed: float = Field(
        default=1,
        ge=0.5,
        le=2,
        description="Speed up the resulting boomerang. 1 is normal speed, 2 is double.",
    )
    video_framerate: int = Field(
        default=25,
        ge=1,
        le=30,
        description="Video framerate (frames per second).",
    )
    flipbook_script_path: str | None = Field(
        default=None,
        description="Path to Python script for flipbook post-processing. Leave empty to skip. Example: C:/scripts/make_flipbook.py",
    )


class LiveModeJobControl(BaseModel):
    """Configure job control for live mode video (recording starts at countdown)."""

    model_config = ConfigDict(title="Job control for live mode video")

    countdown_capture: float = Field(
        default=3.0,
        multiple_of=0.1,
        ge=0,
        le=20,
        description="Countdown in seconds. Video recording begins immediately when countdown starts.",
    )
    post_capture_duration: float = Field(
        default=3.0,
        multiple_of=0.1,
        ge=0.5,
        le=30,
        description="How many seconds to continue recording after the capture moment. User can stop early.",
    )


class LiveModeProcessing(BaseModel):
    """Configure how to process live mode video after capture."""

    model_config = ConfigDict(title="Live mode video processing")

    video_framerate: int = Field(
        default=25,
        ge=1,
        le=60,
        description="Video framerate (frames per second) for recording.",
    )
    img_frame_enable: bool = Field(
        default=False,
        description="Overlay a frame/template image on top of the recorded video.",
    )
    img_frame_file: Annotated[FilePath | None, BeforeValidator(ensure_demoassets)] = Field(
        default=None,
        description="PNG frame image to overlay on the video. Transparent parts reveal the video. File must be in userdata/*",
        json_schema_extra={"list_api": "/api/admin/enumerate/userfiles"},
    )
    repeat_count: int = Field(
        default=1,
        ge=1,
        le=10,
        description="How many times to loop/repeat the recorded clip in the final video. e.g. 3 = 3× countdown duration.",
    )
    boomerang: bool = Field(
        default=False,
        description="Create boomerang effect: video plays forward then in reverse.",
    )
    boomerang_speed: float = Field(
        default=1.0,
        ge=0.5,
        le=2,
        description="Speed multiplier for the boomerang. 1 = normal, 2 = double speed.",
    )


class MulticameraProcessing(BaseModel):
    """Configure stages how to process collage after capture."""

    model_config = ConfigDict(title="Wigglegram-multicamera processing")

    duration: NonNegativeInt = Field(
        default=125,
        ge=100,
        le=500,
        description="Duration of each frame in milliseconds. Wigglegrams look good usually between 100-200ms duration.",
    )
    image_filter: PluginFilters = Field(
        default=PluginFilters("original"),
    )


t_JOBCONTROL = TypeVar("t_JOBCONTROL")
t_PROCESSING = TypeVar("t_PROCESSING")


class BaseConfigurationSet(BaseModel, Generic[t_JOBCONTROL, t_PROCESSING]):
    name: str = Field(
        default="default action",
        description="Name to identify, only used for display in admin center.",
    )

    jobcontrol: t_JOBCONTROL
    processing: t_PROCESSING
    trigger: Trigger


class SingleImageConfigurationSet(BaseConfigurationSet[SingleImageJobControl, SingleImageProcessing]):
    """Configure stages how to process images after capture."""

    model_config = ConfigDict(title="Postprocess single captures")


class CollageConfigurationSet(BaseConfigurationSet[MultiImageJobControl, CollageProcessing]):
    """Configure stages how to process images after capture."""

    model_config = ConfigDict(title="Postprocess collage captures")


class AnimationConfigurationSet(BaseConfigurationSet[MultiImageJobControl, AnimationProcessing]):
    """Configure stages how to process images after capture."""

    model_config = ConfigDict(title="Postprocess animation captures")


class VideoConfigurationSet(BaseConfigurationSet[VideoJobControl, VideoProcessing]):
    """Configure stages how to process images after capture."""

    model_config = ConfigDict(title="Postprocess video captures")


class MulticameraConfigurationSet(BaseConfigurationSet[MulticameraJobControl, MulticameraProcessing]):
    """Configure stages how to process images after capture."""

    model_config = ConfigDict(title="Postprocess multicamera captures")


class LiveModeConfigurationSet(BaseConfigurationSet[LiveModeJobControl, LiveModeProcessing]):
    """Configure live mode video: recording starts at countdown, frame overlay applied."""

    model_config = ConfigDict(title="Live mode video")


class SuperzoomConfigurationSet(BaseConfigurationSet[MultiImageJobControl, SuperzoomProcessing]):
    """Configure superzoom: wide + tele → animated MP4 zoom-in."""

    model_config = ConfigDict(title="Superzoom captures")


class GroupActions(BaseModel):
    """
    Configure actions like capture photo, video, collage and animations.
    """

    model_config = ConfigDict(title="Actions configuration")

    image: list[SingleImageConfigurationSet] = Field(
        default=[
            SingleImageConfigurationSet(
                jobcontrol=SingleImageJobControl(),
                processing=SingleImageProcessing(
                    remove_background=True,
                    img_background_enable=True,
                    img_background_file=Path("userdata/demoassets/backgrounds/background.jpg"),
                    img_frame_enable=True,
                    img_frame_file=Path("userdata/demoassets/frames/frame_image_photobooth-app.png"),
                    texts_enable=True,
                    texts=[
                        TextsConfig(
                            text="Visit photobooth-app.org and build yours!",  # use {date} and {time} to add dynamic texts; cannot use in default because tests will fail that compare images
                            pos_x=1300,
                            pos_y=1250,
                            rotate=0,
                            font_size=30,
                            color=Color("#333333"),
                        )
                    ],
                ),
                trigger=Trigger(
                    ui_trigger=UiTrigger(title="Image", icon="photo_camera"),
                    gpio_trigger=GpioTrigger(pin="27"),
                    keyboard_trigger=KeyboardTrigger(keycode="i"),
                ),
            ),
        ],
        description="Capture single images.",
    )

    collage: list[CollageConfigurationSet] = Field(
        default=[
            CollageConfigurationSet(
                jobcontrol=MultiImageJobControl(
                    ask_approval_each_capture=True,
                    show_individual_captures_in_gallery=True,
                ),
                processing=CollageProcessing(
                    capture_remove_background=True,
                    capture_fill_background_enable=True,
                    capture_fill_background_color=Color("#ffffff"),
                    canvas_width=1920,
                    canvas_height=1280,
                    merge_definition=[
                        CollageMergeDefinition(
                            description="left",
                            pos_x=160,
                            pos_y=220,
                            width=510,
                            height=725,
                            rotate=0,
                            image_filter=PluginFilters("FilterPilgram2.earlybird"),
                        ),
                        CollageMergeDefinition(
                            description="middle predefined",
                            pos_x=705,
                            pos_y=66,
                            width=510,
                            height=725,
                            rotate=0,
                            predefined_image=Path("userdata/demoassets/predefined_images/photobooth-collage-predefined-image.png"),
                            image_filter=PluginFilters("original"),
                        ),
                        CollageMergeDefinition(
                            description="right",
                            pos_x=1245,
                            pos_y=220,
                            width=510,
                            height=725,
                            rotate=0,
                            image_filter=PluginFilters("FilterPilgram2.reyes"),
                        ),
                    ],
                    canvas_img_front_enable=True,
                    canvas_img_front_file=Path("userdata/demoassets/frames/pixabay-poster-2871536_1920.png"),
                    canvas_texts_enable=True,
                    canvas_texts=[
                        TextsConfig(
                            text="Have a nice day :)",
                            pos_x=200,
                            pos_y=1100,
                            rotate=1,
                            color=Color("#333333"),
                        )
                    ],
                ),
                trigger=Trigger(
                    ui_trigger=UiTrigger(title="Collage", icon="auto_awesome_mosaic"),
                    gpio_trigger=GpioTrigger(pin="22"),
                    keyboard_trigger=KeyboardTrigger(keycode="c"),
                ),
            )
        ],
        description="Capture collages consist of one or more still images.",
    )

    animation: list[AnimationConfigurationSet] = Field(
        default=[
            AnimationConfigurationSet(
                jobcontrol=MultiImageJobControl(
                    ask_approval_each_capture=False,
                    show_individual_captures_in_gallery=False,
                    countdown_capture_second_following=0.5,
                ),
                processing=AnimationProcessing(
                    canvas_width=1500,
                    canvas_height=900,
                    merge_definition=[
                        AnimationMergeDefinition(image_filter=PluginFilters("FilterPilgram2.crema")),
                        AnimationMergeDefinition(image_filter=PluginFilters("FilterPilgram2.inkwell")),
                        AnimationMergeDefinition(),
                        AnimationMergeDefinition(),
                        AnimationMergeDefinition(
                            duration=4000,
                            image_filter=PluginFilters("original"),
                            predefined_image=Path("userdata/demoassets/predefined_images/photobooth-gif-animation-predefined-image.png"),
                        ),
                    ],
                ),
                trigger=Trigger(
                    ui_trigger=UiTrigger(title="Animation", icon="animated_images"),
                    gpio_trigger=GpioTrigger(pin="24"),
                    keyboard_trigger=KeyboardTrigger(keycode="g"),
                ),
            ),
        ],
        description="Capture an animation consisting of one or more still images. It's not a video but a low number of still images.",
    )

    video: list[VideoConfigurationSet] = Field(
        default=[
            VideoConfigurationSet(
                jobcontrol=VideoJobControl(),
                processing=VideoProcessing(
                    video_duration=5,
                    boomerang=True,
                    boomerang_speed=2,
                    video_framerate=15,
                ),
                trigger=Trigger(
                    ui_trigger=UiTrigger(title="Boomerang", icon="movie"),
                    gpio_trigger=GpioTrigger(pin="25"),
                    keyboard_trigger=KeyboardTrigger(keycode="v"),
                ),
            ),
            VideoConfigurationSet(
                jobcontrol=VideoJobControl(),
                processing=VideoProcessing(
                    video_duration=5,
                    boomerang=False,
                    video_framerate=25,
                ),
                trigger=Trigger(
                    ui_trigger=UiTrigger(title="Flipbook", icon="photo_album"),
                    gpio_trigger=GpioTrigger(pin="25"),
                    keyboard_trigger=KeyboardTrigger(keycode="f"),
                ),
            ),
        ],
        description="Capture videos from live streaming backend.",
    )

    multicamera: list[MulticameraConfigurationSet] = Field(
        default=[
            MulticameraConfigurationSet(
                jobcontrol=MulticameraJobControl(),
                processing=MulticameraProcessing(),
                trigger=Trigger(
                    ui_trigger=UiTrigger(title="Wigglegram", icon="3d"),
                    gpio_trigger=GpioTrigger(pin="12"),
                    keyboard_trigger=KeyboardTrigger(keycode="w"),
                ),
            ),
        ],
        description="Capture wigglegrams from a multicamera backend.",
    )

    livemode: list[LiveModeConfigurationSet] = Field(
        default=[
            LiveModeConfigurationSet(
                jobcontrol=LiveModeJobControl(
                    countdown_capture=3.0,
                    post_capture_duration=3.0,
                ),
                processing=LiveModeProcessing(
                    video_framerate=25,
                    img_frame_enable=False,
                    img_frame_file=None,
                    boomerang=False,
                ),
                trigger=Trigger(
                    ui_trigger=UiTrigger(title="Live Video", icon="videocam"),
                    gpio_trigger=GpioTrigger(pin="26"),
                    keyboard_trigger=KeyboardTrigger(keycode="l"),
                ),
            ),
        ],
        description="Live mode: video recording starts at countdown, frame overlay can be applied to result.",
    )

    multiangle: list[CollageConfigurationSet] = Field(
        default=[
            CollageConfigurationSet(
                jobcontrol=MultiImageJobControl(
                    ask_approval_each_capture=True,
                    show_individual_captures_in_gallery=True,
                ),
                processing=CollageProcessing(
                    canvas_width=1920,
                    canvas_height=1280,
                    merge_definition=[
                        CollageMergeDefinition(
                            description="angle 1",
                            pos_x=80,
                            pos_y=240,
                            width=860,
                            height=800,
                            rotate=0,
                            image_filter=PluginFilters("original"),
                        ),
                        CollageMergeDefinition(
                            description="angle 2",
                            pos_x=980,
                            pos_y=240,
                            width=860,
                            height=800,
                            rotate=0,
                            image_filter=PluginFilters("original"),
                        ),
                    ],
                    canvas_fill_background_enable=True,
                    canvas_fill_background_color=Color("#0d0d1a"),
                    camera_slot_per_capture=[0, 1],
                ),
                trigger=Trigger(
                    ui_trigger=UiTrigger(title="Multi Angle", icon="camera_alt"),
                    gpio_trigger=GpioTrigger(pin="23"),
                    keyboard_trigger=KeyboardTrigger(keycode="m"),
                ),
            ),
        ],
        description="Multi-angle capture: same layout shape as collage but each slot can be assigned to a different camera/backend via camera_slot_per_capture. Presented as its own action button in the photobooth UI.",
    )

    superzoom: list[SuperzoomConfigurationSet] = Field(
        default=[
            SuperzoomConfigurationSet(
                jobcontrol=MultiImageJobControl(
                    ask_approval_each_capture=False,
                    show_individual_captures_in_gallery=False,
                ),
                processing=SuperzoomProcessing(),
                trigger=Trigger(
                    ui_trigger=UiTrigger(title="Super Zoom", icon="zoom_in"),
                    gpio_trigger=GpioTrigger(pin="24"),
                    keyboard_trigger=KeyboardTrigger(keycode="z"),
                ),
            ),
        ],
        description="Superzoom: wide (cam0) + tele (cam1) → animated MP4 with zoom-in effect.",
    )

