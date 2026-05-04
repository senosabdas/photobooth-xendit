from __future__ import annotations

import logging
import math
import os
import subprocess
import uuid
from dataclasses import dataclass, field
from pathlib import Path

import cv2

from .... import LOG_PATH
from ..context import VideoContext
from ..pipeline import NextStep, PipelineStep

logger = logging.getLogger(__name__)


@dataclass
class LiveModeLayoutInfo:
    """Layout info extracted from the triggering photo action, used to composite the livemode video."""

    canvas_width: int = 1920
    canvas_height: int = 1280
    photo_slots: list = field(default_factory=list)  # list of dicts: {pos_x, pos_y, width, height, rotate}
    bg_color: str | None = None          # hex like "#2e6f40", None = black
    bg_image_file: Path | None = None    # background image behind slots
    frame_file: Path | None = None       # PNG frame overlaid on top


class BoomerangStep(PipelineStep):
    def __init__(self, boomerang_speed: float) -> None:
        self.boomerang_speed: float = boomerang_speed

    def __call__(self, context: VideoContext, next_step: NextStep) -> None:
        r"""
        ffmpeg -i [input path] -vf reverse -af areverse [dest path]

        # call ffmpeg command to create boomerang
        # ffmpeg -i input_loop.mp4 -filter_complex "[0]reverse[r];[0][r]concat,loop=5:250,setpts=N/55/TB" output_looped_video.mp4

        # https://www.bannerbear.com/blog/how-to-make-instagrams-boomerang-effect-with-ffmpeg/
        # ffmpeg -i input.mp4 -filter_complex "[0:v]reverse[r];[0:v][r]concat=n=2:v=1[outv]" -map "[outv]" output.mp4
        # ffmpeg -i output.mp4 -vf "setpts=1/2*PTS" output_fast.mp4

        # https://video.stackexchange.com/a/12906
        # ffmpeg -stream_loop 3 -i .\output_looped_video.mp4 -c copy output-stream.mp4

        # https://medium.com/@caglarispirli/make-boomerang-w-single-ffmpeg-command-ae6c672acb7
        # ffmpeg -i avmsakini_story.mp4 -filter_complex “[0]trim=start=3.5:end=5.5,setpts=0.5*PTS-STARTPTS,
        # split[out0][out1];[out0]reverse[r];[out1][r]concat,loop=2:250,setpts=N/25/TB[out]” -map [out] out4.mp4

        """

        # get the number of frames. This is later used to avoid duplicate frames when concatinating videos
        frame_count = int(cv2.VideoCapture(str(context.video_in)).get(cv2.CAP_PROP_FRAME_COUNT))
        speed = round(1 / self.boomerang_speed, 1)

        # generate temp filename to record to
        mp4_output_filepath = Path("tmp", f"boomerang_{uuid.uuid4().hex}").with_suffix(".mp4")

        command_general_options = [
            "-hide_banner",
            "-loglevel",
            "info",
            "-y",
        ]
        command_video_input = [
            "-i",
            str(context.video_in),
        ]
        command_video_output = [
            "-filter_complex",
            f"[0:v]trim=start_frame=1:end_frame={str(frame_count - 1)},reverse[rt];[0:v][rt]concat=n=2:v=1,setpts={speed}*PTS[outv]",
            "-map",
            "[outv]",
            "-movflags",
            "+faststart",
        ]

        ffmpeg_command = ["ffmpeg"] + command_general_options + command_video_input + command_video_output + [str(mp4_output_filepath)]
        try:
            subprocess.run(
                args=ffmpeg_command,
                check=True,
                env=dict(os.environ, FFREPORT=f"file={LOG_PATH}/ffmpeg-boomerang-last.log:level=32"),
            )
        except Exception as exc:
            logger.exception(exc)
            raise RuntimeError(f"error processing boomerang video, error: {exc}") from exc

        context.video_processed = mp4_output_filepath

        next_step(context)


class VideoFrameOverlayStep(PipelineStep):
    """Overlay a PNG frame (with transparent window) on top of the video using FFmpeg."""

    def __init__(self, frame_file: Path) -> None:
        self.frame_file = frame_file

    def __call__(self, context: VideoContext, next_step: NextStep) -> None:
        video_source = context.video_processed if context.video_processed else context.video_in

        # get video dimensions using cv2
        cap = cv2.VideoCapture(str(video_source))
        vid_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        vid_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        cap.release()

        mp4_output_filepath = Path("tmp", f"frameoverlay_{uuid.uuid4().hex}").with_suffix(".mp4")

        command = [
            "ffmpeg",
            "-hide_banner", "-loglevel", "info", "-y",
            "-i", str(video_source),
            "-i", str(self.frame_file),
            "-filter_complex",
            f"[1:v]scale={vid_w}:{vid_h}:flags=lanczos[fr];[0:v][fr]overlay=0:0:format=auto",
            "-movflags", "+faststart",
            str(mp4_output_filepath),
        ]

        try:
            subprocess.run(
                args=command,
                check=True,
                env=dict(os.environ, FFREPORT=f"file={LOG_PATH}/ffmpeg-frameoverlay-last.log:level=32"),
            )
        except Exception as exc:
            logger.exception(exc)
            raise RuntimeError(f"error applying frame overlay to video, error: {exc}") from exc

        context.video_processed = mp4_output_filepath

        next_step(context)


class VideoRepeatStep(PipelineStep):
    """Repeat the video N times using FFmpeg stream_loop (stream copy, no re-encode)."""

    def __init__(self, repeat_count: int) -> None:
        self.repeat_count = max(1, repeat_count)

    def __call__(self, context: VideoContext, next_step: NextStep) -> None:
        if self.repeat_count <= 1:
            next_step(context)
            return

        video_source = context.video_processed if context.video_processed else context.video_in
        output = Path("tmp", f"repeat_{uuid.uuid4().hex}").with_suffix(".mp4")

        command = [
            "ffmpeg",
            "-hide_banner", "-loglevel", "info", "-y",
            "-stream_loop", str(self.repeat_count - 1),
            "-i", str(video_source),
            "-c", "copy",
            "-movflags", "+faststart",
            str(output),
        ]

        try:
            subprocess.run(
                command,
                check=True,
                env=dict(os.environ, FFREPORT=f"file={LOG_PATH}/ffmpeg-repeat-last.log:level=32"),
            )
        except Exception as exc:
            logger.exception(exc)
            raise RuntimeError(f"error repeating video: {exc}") from exc

        context.video_processed = output
        next_step(context)


def _render_bg_png(width: int, height: int, bg_color: str | None, bg_image_file: Path | None) -> Path:
    """Render a solid-color or image background as a PNG for FFmpeg input."""
    from PIL import Image as _PILImage

    if bg_color:
        c = bg_color.lstrip("#")[:6]  # strip alpha if present
        if len(c) == 3:
            c = c[0] * 2 + c[1] * 2 + c[2] * 2  # expand short hex #abc → #aabbcc
        rgb = tuple(int(c[i : i + 2], 16) for i in (0, 2, 4))
        canvas = _PILImage.new("RGB", (width, height), rgb)  # type: ignore[arg-type]
    else:
        canvas = _PILImage.new("RGB", (width, height), (0, 0, 0))

    if bg_image_file and Path(bg_image_file).is_file():
        bg = _PILImage.open(bg_image_file).convert("RGB").resize((width, height))
        canvas.paste(bg, (0, 0))

    out = Path("tmp", f"lm_bg_{uuid.uuid4().hex}.png")
    canvas.save(str(out))
    return out


def _probe_video_duration(p: Path) -> float:
    """Best-effort video duration in seconds. Tries cv2 first, falls back to ffprobe.
    Returns 0.0 on failure."""
    cap = cv2.VideoCapture(str(p))
    try:
        fps = cap.get(cv2.CAP_PROP_FPS) or 0
        frames = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
        if fps > 0 and frames > 0:
            return frames / fps
    finally:
        cap.release()

    # Fallback: ffprobe (more reliable for freshly-written MP4s)
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(p)],
            capture_output=True, text=True, timeout=5,
        )
        return float(result.stdout.strip()) if result.returncode == 0 and result.stdout.strip() else 0.0
    except Exception:
        return 0.0


def composite_slot_videos(video_files: list[Path], layout_info: LiveModeLayoutInfo, max_duration: float = 30.0) -> Path:
    """Composite N separate per-slot videos into one canvas video. Each video fills its own slot.
    Shorter recordings are padded with their last frame so the output runs as long as the longest
    recording — otherwise the first (shortest) capture would cut everything short."""
    slots = layout_info.photo_slots
    n = len(video_files)
    CW = layout_info.canvas_width - (layout_info.canvas_width % 2)
    CH = layout_info.canvas_height - (layout_info.canvas_height % 2)
    fps = 25

    durations = [_probe_video_duration(vf) for vf in video_files]
    longest = max(durations) if durations else 0.0
    target_dur = min(longest, max_duration + 1.0) if longest > 0 else max_duration
    if target_dur <= 0:
        target_dur = max_duration
    base_dur = target_dur + 0.2  # small buffer so base outlives slot inputs
    logger.info(f"composite_slot_videos: durations={[round(d, 2) for d in durations]} target={target_dur:.2f}s")

    output = Path("tmp", f"multislot_{uuid.uuid4().hex}").with_suffix(".mp4")

    ffmpeg_inputs: list[str] = []
    for vf in video_files:
        ffmpeg_inputs += ["-i", str(vf)]

    filter_parts: list[str] = []
    next_input = n

    if layout_info.bg_image_file and Path(layout_info.bg_image_file).is_file():
        ffmpeg_inputs += ["-loop", "1", "-t", f"{base_dur:.3f}", "-r", str(fps), "-i", str(layout_info.bg_image_file)]
        bg_idx = next_input
        next_input += 1
        filter_parts.append(f"[{bg_idx}:v]scale={CW}:{CH}:flags=lanczos[base]")
    else:
        color_hex = (layout_info.bg_color or "#000000").lstrip("#")[:6]
        if len(color_hex) == 3:
            color_hex = color_hex[0] * 2 + color_hex[1] * 2 + color_hex[2] * 2
        filter_parts.append(f"color=c=0x{color_hex}:s={CW}x{CH}:r={fps}:d={base_dur:.3f}[base]")

    frame_idx: int | None = None
    if layout_info.frame_file and Path(layout_info.frame_file).is_file():
        ffmpeg_inputs += ["-loop", "1", "-t", f"{base_dur:.3f}", "-r", str(fps), "-i", str(layout_info.frame_file)]
        frame_idx = next_input
        next_input += 1

    for i in range(n):
        slot = slots[i] if i < len(slots) else slots[-1]
        sw = slot["width"] - (slot["width"] % 2)
        sh = slot["height"] - (slot["height"] % 2)
        rot = slot.get("rotate", 0)
        # Pad each video to target_dur with its last frame so finished slots freeze instead of
        # ending the chain (overlay without shortest=1 keeps composing while inputs have frames).
        pad_amount = max(0.0, target_dur - durations[i]) if durations[i] > 0 else 0.0
        tpad_filter = f"tpad=stop_mode=clone:stop_duration={pad_amount:.3f}," if pad_amount > 0.01 else ""
        scale_crop = (
            f"scale={sw}:{sh}:force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop={sw}:{sh}"
        )
        if rot:
            rad = math.radians(rot)
            filter_parts.append(f"[{i}:v]{tpad_filter}{scale_crop},rotate={rad:.6f}:ow={sw}:oh={sh}:c=black[vslot{i}]")
        else:
            filter_parts.append(f"[{i}:v]{tpad_filter}{scale_crop}[vslot{i}]")

    current = "base"
    for i in range(n):
        slot = slots[i] if i < len(slots) else slots[-1]
        out_label = f"tmp{i}"
        # No shortest=1: padded slots already match target_dur, base canvas is longer (buffer)
        filter_parts.append(f"[{current}][vslot{i}]overlay={slot['pos_x']}:{slot['pos_y']}[{out_label}]")
        current = out_label

    if frame_idx is not None:
        filter_parts.append(f"[{frame_idx}:v]scale={CW}:{CH}:flags=lanczos[frame_sc]")
        filter_parts.append(f"[{current}][frame_sc]overlay=0:0:format=auto[vout]")
        current = "vout"

    command = [
        "ffmpeg",
        "-hide_banner", "-loglevel", "info", "-y",
        *ffmpeg_inputs,
        "-filter_complex", ";".join(filter_parts),
        "-map", f"[{current}]",
        "-t", f"{target_dur:.3f}",  # final cap = longest recording duration
        "-movflags", "+faststart",
        str(output),
    ]

    try:
        subprocess.run(
            command,
            check=True,
            env=dict(os.environ, FFREPORT=f"file={LOG_PATH}/ffmpeg-multislot-last.log:level=32"),
        )
    except Exception as exc:
        logger.exception(exc)
        raise RuntimeError(f"error compositing slot videos: {exc}") from exc

    return output


class VideoSlotLayoutStep(PipelineStep):
    """Composite live video into a canvas layout: video scaled into photo slots, frame PNG on top."""

    def __init__(self, layout_info: LiveModeLayoutInfo) -> None:
        self.layout = layout_info

    def __call__(self, context: VideoContext, next_step: NextStep) -> None:
        video_source = context.video_processed if context.video_processed else context.video_in
        info = self.layout
        slots = info.photo_slots
        # libx264 requires even dimensions — round down
        CW = info.canvas_width - (info.canvas_width % 2)
        CH = info.canvas_height - (info.canvas_height % 2)

        fps = 25
        vid_duration = 31.0  # safe cap; shortest=1 on overlays stops at actual video end

        output = Path("tmp", f"slotlayout_{uuid.uuid4().hex}").with_suffix(".mp4")
        has_slots = bool(slots)
        bg_png: Path | None = None

        ffmpeg_inputs: list[str] = ["-i", str(video_source)]
        filter_parts: list[str] = []
        next_input = 1

        if has_slots:
            if info.bg_image_file and Path(info.bg_image_file).is_file():
                # Background image: loop with explicit duration limit
                ffmpeg_inputs += ["-loop", "1", "-t", f"{vid_duration:.3f}", "-r", str(fps), "-i", str(info.bg_image_file)]
                bg_idx = next_input
                next_input += 1
                filter_parts.append(f"[{bg_idx}:v]scale={CW}:{CH}:flags=lanczos[base]")
            else:
                # Solid color via lavfi — no file input needed, finite duration
                color_hex = (info.bg_color or "#000000").lstrip("#")[:6]
                if len(color_hex) == 3:
                    color_hex = color_hex[0] * 2 + color_hex[1] * 2 + color_hex[2] * 2
                filter_parts.append(
                    f"color=c=0x{color_hex}:s={CW}x{CH}:r={fps}:d={vid_duration:.3f}[base]"
                )

        frame_idx: int | None = None
        if info.frame_file and Path(info.frame_file).is_file():
            # Frame PNG: loop with explicit duration limit
            ffmpeg_inputs += ["-loop", "1", "-t", f"{vid_duration:.3f}", "-r", str(fps), "-i", str(info.frame_file)]
            frame_idx = next_input
            next_input += 1

        if has_slots:
            n = len(slots)
            if n == 1:
                filter_parts.append("[0:v]copy[vin0]")
            else:
                filter_parts.append(f"[0:v]split={n}" + "".join(f"[vin{i}]" for i in range(n)))

            for i, slot in enumerate(slots):
                # Even dimensions required by libx264
                sw = slot["width"] - (slot["width"] % 2)
                sh = slot["height"] - (slot["height"] % 2)
                rot = slot.get("rotate", 0)
                scale_crop = (
                    f"scale={sw}:{sh}:force_original_aspect_ratio=increase:flags=lanczos,"
                    f"crop={sw}:{sh}"
                )
                if rot:
                    rad = math.radians(rot)
                    filter_parts.append(
                        f"[vin{i}]{scale_crop},rotate={rad:.6f}:ow={sw}:oh={sh}:c=black[vslot{i}]"
                    )
                else:
                    filter_parts.append(f"[vin{i}]{scale_crop}[vslot{i}]")

            current = "base"
            for i, slot in enumerate(slots):
                out_label = f"tmp{i}"
                filter_parts.append(
                    f"[{current}][vslot{i}]overlay={slot['pos_x']}:{slot['pos_y']}:shortest=1[{out_label}]"
                )
                current = out_label
        else:
            filter_parts.append(
                f"[0:v]scale={CW}:{CH}:force_original_aspect_ratio=increase:flags=lanczos,"
                f"crop={CW}:{CH}[vcov]"
            )
            current = "vcov"

        if frame_idx is not None:
            # Scale frame, then overlay — use shortest=1 to stop when video ends
            filter_parts.append(f"[{frame_idx}:v]scale={CW}:{CH}:flags=lanczos[frame_sc]")
            filter_parts.append(f"[{current}][frame_sc]overlay=0:0:format=auto:shortest=1[vout]")
            current = "vout"

        command = [
            "ffmpeg",
            "-hide_banner", "-loglevel", "info", "-y",
            *ffmpeg_inputs,
            "-filter_complex", ";".join(filter_parts),
            "-map", f"[{current}]",
            "-t", f"{vid_duration:.3f}",  # hard cap on output duration
            "-movflags", "+faststart",
            str(output),
        ]

        try:
            subprocess.run(
                command,
                check=True,
                env=dict(os.environ, FFREPORT=f"file={LOG_PATH}/ffmpeg-slotlayout-last.log:level=32"),
            )
        except Exception as exc:
            logger.exception(exc)
            raise RuntimeError(f"error building video slot layout: {exc}") from exc
        finally:
            if bg_png:
                try:
                    bg_png.unlink(missing_ok=True)
                except Exception:
                    pass

        context.video_processed = output
        next_step(context)
