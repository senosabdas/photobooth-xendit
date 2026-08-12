from __future__ import annotations

import logging
import shutil
import traceback
from pathlib import Path

from PIL import Image, ImageOps

from ...appconfig import appconfig
from ...database.models import Mediaitem
from ...utils.media_encode import encode
from ...utils.metrics_timer import MetricsTimer
from ..config.groups.actions import AnimationProcessing, CollageProcessing, LiveModeProcessing, MulticameraProcessing, SingleImageProcessing, VideoProcessing
from .context import AnimationContext, CollageContext, ImageContext, MulticameraContext, VideoContext
from .pipeline import NextStep, Pipeline, PipelineStep
from .steps.animation import AlignSizesStep
from .steps.animation_collage_shared import AddPredefinedImagesStep, PasteQrSlotsStep, PostPredefinedImagesStep
from .steps.collage import MergeCollageStep
from .steps.image import FillBackgroundStep, ImageFrameStep, ImageMountStep, PluginFilterStep, RemovebgStep, TextStep
from .steps.multicamera import AlignAsPerCalibrationStep
from .steps.video import BoomerangStep, LiveModeLayoutInfo, VideoFrameOverlayStep, VideoRepeatStep, VideoSlotLayoutStep, composite_slot_videos

logger = logging.getLogger(__name__)


def process_image_inner(file_in: Path, config: SingleImageProcessing, preview: bool):
    """
    Unified handling of images that are just one single capture: 1pictaken (singleimages) and stills that are used in collages or animation
    Since config is different and also can depend on the current number of the image in the capture sequence,
    the config has to be determined externally.

    Preview is true if we need a quick generation of a preview for filter selection. Used to save CPU
    """

    image = Image.open(file_in)
    ImageOps.exif_transpose(image, in_place=True)  # to correct for any orientation set.

    context = ImageContext(image, preview)
    steps = []

    # assemble pipeline
    if config.remove_background and not preview:
        steps.append(RemovebgStep(model_name=appconfig.mediaprocessing.remove_background_model))

    if config.img_background_enable:
        if not config.img_background_file:
            raise ValueError("image background enabled, but no file given")
        steps.append(ImageMountStep(config.img_background_file))

    if config.fill_background_enable:
        steps.append(FillBackgroundStep(config.fill_background_color))

    if config.image_filter:
        steps.append(PluginFilterStep(config.image_filter))

    if config.img_frame_enable:
        if not config.img_frame_file:
            raise ValueError("image frame enabled, but no file given")
        steps.append(ImageFrameStep(config.img_frame_file))

    if config.texts_enable:
        steps.append(TextStep(config.texts))

    # finished assembly

    # setup pipeline.
    pipeline = Pipeline[ImageContext](*steps)

    def _error_handler(error: Exception, context: ImageContext, next_step: NextStep) -> None:
        traceback.print_exception(error)
        logger.error(f"Error applying step, error: {error}")
        raise error

    # execute pipeline
    with MetricsTimer(process_image_inner.__name__):
        pipeline(context, _error_handler)

    # get result
    manipulated_image = context.image
    manipulated_image = manipulated_image.convert("RGB") if manipulated_image.mode in ("RGBA", "P") else manipulated_image

    return manipulated_image


def process_phase1images(file_in: Path, mediaitem: Mediaitem):
    manipulated_image = process_image_inner(file_in, SingleImageProcessing(**mediaitem.pipeline_config), preview=False)

    ## final: save full result and create scaled versions
    # complete processed version (unprocessed and processed are different here)
    encode([manipulated_image], mediaitem.processed)

    return mediaitem


def process_video(video_in: Path, mediaitem: Mediaitem):
    # get config from mediaitem, that is passed as json dict (model_dump) along with it
    config = VideoProcessing(**mediaitem.pipeline_config)

    context = VideoContext(video_in)
    steps = []

    if config.boomerang:
        steps.append(BoomerangStep(config.boomerang_speed))

    # setup pipeline.
    pipeline = Pipeline[VideoContext](*steps)
    with MetricsTimer(process_video.__name__):
        pipeline(context)

    # get result
    video_processed = context.video_processed if context.video_processed else context.video_in  # if pipeline was empty, use input as output

    # create final video
    shutil.move(video_processed, mediaitem.unprocessed)
    # complete processed version (unprocessed and processed are same here for this one)
    shutil.copy2(mediaitem.unprocessed, mediaitem.processed)


def process_livemode_video(video_in: Path, mediaitem: Mediaitem, layout_info: LiveModeLayoutInfo | None = None):
    """Process live mode video: composite into action layout (if provided) or apply own frame, then save as MP4."""
    config = LiveModeProcessing(**mediaitem.pipeline_config)

    context = VideoContext(video_in)
    steps = []

    if config.boomerang:
        steps.append(BoomerangStep(config.boomerang_speed))

    if config.repeat_count > 1:
        steps.append(VideoRepeatStep(config.repeat_count))

    if layout_info is not None:
        steps.append(VideoSlotLayoutStep(layout_info))
    elif config.img_frame_enable and config.img_frame_file:
        steps.append(VideoFrameOverlayStep(config.img_frame_file))

    pipeline = Pipeline[VideoContext](*steps)
    with MetricsTimer(process_livemode_video.__name__):
        pipeline(context)

    video_processed = context.video_processed if context.video_processed else context.video_in

    shutil.move(video_processed, mediaitem.unprocessed)
    shutil.copy2(mediaitem.unprocessed, mediaitem.processed)


def process_and_generate_collage(files_in: list[Path], mediaitem: Mediaitem):
    # get config from mediaitem, that is passed as json dict (model_dump) along with it
    config = CollageProcessing(**mediaitem.pipeline_config)

    ## prepare: create canvas and input images
    canvas_size = (config.canvas_width, config.canvas_height)
    canvas = Image.new("RGBA", canvas_size, color=None)
    collage_images: list[Image.Image] = [Image.open(image_in) for image_in in files_in]

    context = CollageContext(canvas, collage_images)
    steps_phase1: list[PipelineStep[CollageContext]] = []
    steps_phase1.append(AddPredefinedImagesStep(config.merge_definition))
    steps_phase1.append(PostPredefinedImagesStep(config.merge_definition))
    steps_phase1.append(MergeCollageStep(config.merge_definition))
    pipeline = Pipeline[CollageContext](*steps_phase1)
    pipeline(context)

    canvas = context.canvas

    ## phase 2
    context = ImageContext(canvas, False)
    steps_phase2: list[PipelineStep[ImageContext]] = []

    # assemble pipeline
    if config.canvas_img_background_enable:
        if not config.canvas_img_background_file:
            raise ValueError("image background enabled, but no file given")
        steps_phase2.append(ImageMountStep(config.canvas_img_background_file))

    if config.canvas_fill_background_enable:
        steps_phase2.append(FillBackgroundStep(config.canvas_fill_background_color))

    # Determine frame vs QR render order based on canvas_img_front_z vs QR slot pos_z.
    # QR slots with pos_z > canvas_img_front_z render AFTER frame (on top).
    # QR slots with pos_z <= canvas_img_front_z render BEFORE frame (below frame).
    qr_slots = [s for s in config.merge_definition if getattr(s, "slot_type", "") == "qr"]
    frame_z = config.canvas_img_front_z  # default -1 → all QR (pos_z ≥ 0) are on top

    qr_below_frame = [s for s in qr_slots if s.pos_z <= frame_z]
    qr_above_frame = [s for s in qr_slots if s.pos_z > frame_z]

    if qr_below_frame:
        steps_phase2.append(PasteQrSlotsStep(qr_below_frame))

    if config.canvas_img_front_enable:
        if not config.canvas_img_front_file:
            raise ValueError("image frame enabled, but no file given")
        steps_phase2.append(ImageMountStep(config.canvas_img_front_file, reverse=True))

    if qr_above_frame:
        steps_phase2.append(PasteQrSlotsStep(qr_above_frame))

    if config.canvas_texts_enable:
        steps_phase2.append(TextStep(config.canvas_texts))

    pipeline = Pipeline[ImageContext](*steps_phase2)
    with MetricsTimer(process_and_generate_collage.__name__):
        pipeline(context)

    canvas = context.image

    ## create mediaitem
    canvas = canvas.convert("RGB") if canvas.mode in ("RGBA", "P") else canvas
    encode([canvas], mediaitem.unprocessed)
    # complete processed version (unprocessed and processed are same here for this one)
    shutil.copy2(mediaitem.unprocessed, mediaitem.processed)


def process_and_generate_animation(files_in: list[Path], mediaitem: Mediaitem):
    # get config from mediaitem, that is passed as json dict (model_dump) along with it
    config = AnimationProcessing(**mediaitem.pipeline_config)

    ## prepare: create canvas
    canvas_size = (config.canvas_width, config.canvas_height)

    ## stage: merge captured images and predefined to one image with transparency
    animation_images: list[Image.Image] = [Image.open(image_in) for image_in in files_in]

    context = AnimationContext(animation_images)
    steps = []
    steps.append(AddPredefinedImagesStep(config.merge_definition))
    steps.append(PostPredefinedImagesStep(config.merge_definition))
    steps.append(AlignSizesStep(canvas_size))

    pipeline = Pipeline[AnimationContext](*steps)
    with MetricsTimer(process_and_generate_animation.__name__):
        pipeline(context)

    ## create mediaitem
    encode(context.images, mediaitem.unprocessed, durations=[definition.duration for definition in config.merge_definition])
    # complete processed version (unprocessed and processed are same here for this one)
    shutil.copy2(mediaitem.unprocessed, mediaitem.processed)


def process_and_generate_animation_as_mp4(files_in: list[Path], mediaitem: Mediaitem):
    """Encode the same animation frames as MP4 (H.264) with constant frame rate.
    Uses average frame duration from merge_definition as the fixed per-frame duration."""
    config = AnimationProcessing(**mediaitem.pipeline_config)
    canvas_size = (config.canvas_width, config.canvas_height)

    animation_images: list[Image.Image] = [Image.open(image_in) for image_in in files_in]
    context = AnimationContext(animation_images)
    steps = [
        AddPredefinedImagesStep(config.merge_definition),
        PostPredefinedImagesStep(config.merge_definition),
        AlignSizesStep(canvas_size),
    ]
    pipeline = Pipeline[AnimationContext](*steps)
    with MetricsTimer(process_and_generate_animation_as_mp4.__name__):
        pipeline(context)

    durations = [d.duration for d in config.merge_definition]
    avg_duration_ms = sum(durations) // max(len(durations), 1)

    encode(context.images, mediaitem.unprocessed, durations=avg_duration_ms)
    shutil.copy2(mediaitem.unprocessed, mediaitem.processed)


def process_and_generate_superzoom(input_files: list[Path], mediaitem: Mediaitem):
    """Generate superzoom MP4: stitch tele into wide crop area, then animate zoom.

    No cross-dissolve — the tele image is composited directly into the crop region of the
    wide so the zoom animation reveals tele-quality pixels without any blend transition.
    """
    from ..config.groups.actions import SuperzoomProcessing

    config = SuperzoomProcessing(**mediaitem.pipeline_config)
    W, H = config.canvas_width, config.canvas_height
    frame_ms = 1000 // config.fps

    if not input_files:
        raise ValueError("superzoom needs at least one input image; got none")
    # Superzoom needs a wide + a tele capture. If only one arrived (e.g. camera_slot_per_capture
    # was misconfigured with a single slot, or one backend timed out), degrade gracefully by
    # reusing the wide as the tele so we still emit a valid MP4 instead of crashing on [1].
    wide_path = input_files[0]
    tele_path = input_files[1] if len(input_files) > 1 else input_files[0]
    if len(input_files) < 2:
        logger.warning("superzoom got %d input image(s); reusing wide as tele (no real zoom detail)", len(input_files))

    wide = Image.open(wide_path)
    tele = Image.open(tele_path)
    ImageOps.exif_transpose(wide, in_place=True)
    ImageOps.exif_transpose(tele, in_place=True)
    wide = wide.resize((W, H), Image.LANCZOS).convert("RGB")

    # Crop area in canvas coordinates
    fx, fy = config.focus_x, config.focus_y
    cw = W / config.zoom_factor
    ch = H / config.zoom_factor
    cx = max(0.0, min(fx * W - cw / 2, W - cw))
    cy = max(0.0, min(fy * H - ch / 2, H - ch))

    # Stitch: resize tele to the crop area and paste into wide composite
    tele_patch = tele.resize((int(cw), int(ch)), Image.LANCZOS).convert("RGB")
    composite = wide.copy()
    composite.paste(tele_patch, (int(cx), int(cy)))

    # Original tele at full canvas size — used for the fade-in and hold frames
    tele_canvas = tele.resize((W, H), Image.LANCZOS).convert("RGB")

    hold_count = max(1, config.hold_duration_ms // frame_ms)
    zoom_count = max(2, config.zoom_duration_ms // frame_ms)

    def _ease(t: float) -> float:
        return 3 * t**2 - 2 * t**3

    n = max(1, zoom_count - 1)
    zoom_te = [_ease(i / n) for i in range(zoom_count)]

    # ── Generate canvas-size animation frames (same logic as uncrop preview) ──
    # Pure centered zoom on tele region with crossfade to tele image.
    ds = config.dissolve_start
    tele_cx, tele_cy = cx + cw / 2, cy + ch / 2

    def _hold_wide() -> Image.Image:
        return composite.copy()

    def _hold_tele() -> Image.Image:
        return tele_canvas.copy()

    zoom_frames: list[Image.Image] = []
    for i in range(zoom_count):
        te = zoom_te[i]
        sw = W - te * (W - cw)
        sh = H - te * (H - ch)
        sx = tele_cx - sw / 2  # unclamped — may be negative
        sy = tele_cy - sh / 2

        frame = Image.new("RGB", (W, H), (0, 0, 0))
        sxC = max(0.0, sx)
        syC = max(0.0, sy)
        sxE = min(float(W), sx + sw)
        syE = min(float(H), sy + sh)
        swC = sxE - sxC
        shC = syE - syC
        if swC > 0 and shC > 0:
            src = composite.crop((int(sxC), int(syC), int(sxC + swC), int(syC + shC)))
            dwC = max(1, int(round(swC / sw * W)))
            dhC = max(1, int(round(shC / sh * H)))
            dxC = int(round((sxC - sx) / sw * W))
            dyC = int(round((syC - sy) / sh * H))
            frame.paste(src.resize((dwC, dhC), Image.LANCZOS), (dxC, dyC))

        if te >= ds and ds < 1.0:
            alpha = min(1.0, (te - ds) / max(1e-6, 1.0 - ds))
            tele_dx = round((cx - sx) / sw * W)
            tele_dy = round((cy - sy) / sh * H)
            tele_dw = max(1, round(cw / sw * W))
            tele_dh = max(1, round(ch / sh * H))
            tele_layer = frame.copy()
            tele_layer.paste(tele.resize((tele_dw, tele_dh), Image.LANCZOS).convert("RGB"), (tele_dx, tele_dy))
            frame = Image.blend(frame, tele_layer, alpha)
        zoom_frames.append(frame)

    frames = []
    rev = list(reversed(zoom_frames))
    if config.bounce:
        if config.start_from_tele:
            for _ in range(hold_count): frames.append(_hold_tele())
            frames.extend(rev)
            for _ in range(hold_count): frames.append(_hold_wide())
            frames.extend(zoom_frames)
            for _ in range(hold_count): frames.append(_hold_tele())
        else:
            for _ in range(hold_count): frames.append(_hold_wide())
            frames.extend(zoom_frames)
            for _ in range(hold_count): frames.append(_hold_tele())
            frames.extend(rev)
            for _ in range(hold_count): frames.append(_hold_wide())
    elif config.start_from_tele:
        for _ in range(hold_count): frames.append(_hold_tele())
        frames.extend(rev)
        for _ in range(hold_count): frames.append(_hold_wide())
    else:
        for _ in range(hold_count): frames.append(_hold_wide())
        frames.extend(zoom_frames)
        for _ in range(hold_count): frames.append(_hold_tele())

    # ── Output crop: literal crop of the full-canvas animation ──
    # Same animation as uncrop view, just sliced to the wide_crop window.
    # No viewport interpolation, no AR-locking — what you see in uncrop preview
    # is exactly what gets cropped here.
    if config.output_crop_enabled:
        wcx = max(0, min(config.wide_crop_x, W - max(1, config.wide_crop_w)))
        wcy = max(0, min(config.wide_crop_y, H - max(1, config.wide_crop_h)))
        wcw = max(1, min(config.wide_crop_w, W - wcx))
        wch = max(1, min(config.wide_crop_h, H - wcy))
        frames = [f.crop((wcx, wcy, wcx + wcw, wcy + wch)) for f in frames]

    with MetricsTimer(process_and_generate_superzoom.__name__):
        encode(frames, mediaitem.unprocessed, durations=frame_ms)
    shutil.copy2(mediaitem.unprocessed, mediaitem.processed)


def process_wigglegram_inner(files_in: list[Path], config: MulticameraProcessing, preview: bool) -> list[Image.Image]:
    ## stage: merge captured images and predefined to one image with transparency
    multicamera_images: list[Image.Image] = [Image.open(image_in) for image_in in files_in]

    context = MulticameraContext(multicamera_images)
    steps = []
    steps.append(AlignAsPerCalibrationStep())
    # steps.append(AutoPivotPointStep())
    # steps.append(OffsetPerOpticalFlowStep())
    # steps.append(CropCommonAreaStep())

    pipeline = Pipeline[MulticameraContext](*steps)
    with MetricsTimer(process_and_generate_wigglegram.__name__):
        pipeline(context)

    return context.images


def process_and_generate_wigglegram(files_in: list[Path], mediaitem: Mediaitem):
    # get config from mediaitem, that is passed as json dict (model_dump) along with it
    config = MulticameraProcessing(**mediaitem.pipeline_config)
    manipulated_image = process_wigglegram_inner(files_in, config, preview=False)

    ## finalize, create sequence and save
    # sequence like 1-2-3-4-3-2-restart
    sequence_images = manipulated_image
    sequence_images = sequence_images + list(reversed(sequence_images[1 : len(sequence_images) - 1]))  # add reversed list except first+last item
    encode(sequence_images, mediaitem.unprocessed, durations=config.duration)
    # unprocessed and processed are same here for now
    shutil.copy2(mediaitem.unprocessed, mediaitem.processed)

    return mediaitem
