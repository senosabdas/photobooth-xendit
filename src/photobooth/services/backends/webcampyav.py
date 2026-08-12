"""
pyav webcam implementation backend
"""

import io
import logging
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Condition

import av
from av.codec import Capabilities, Codec
from av.codec.codec import UnknownCodecError
from av.video.reformatter import Interpolation, VideoReformatter
from simplejpeg import encode_jpeg_yuv_planes

from ...utils.helper import filename_str_time
from ...utils.resilientservice import PermanentFault
from ...utils.stoppablethread import StoppableThread
from ..config.groups.cameras import GroupCameraPyav
from .abstractbackend import AbstractBackend, GeneralBytesResult

logger = logging.getLogger(__name__)

input_ffmpeg_device = None
# determine the input device based on platform
if sys.platform == "win32":
    # https://ffmpeg.org/ffmpeg-devices.html#dshow  https://trac.ffmpeg.org/wiki/DirectShow
    input_ffmpeg_device = "dshow"
elif sys.platform == "darwin":
    # https://ffmpeg.org/ffmpeg-devices.html#avfoundation
    input_ffmpeg_device = "avfoundation"
elif sys.platform == "linux":
    # https://ffmpeg.org/ffmpeg-devices.html#video4linux2_002c-v4l2
    input_ffmpeg_device = "v4l2"


class WebcamPyavBackend(AbstractBackend):
    def __init__(self, config: GroupCameraPyav):
        self._config: GroupCameraPyav = config
        super().__init__(orientation=config.orientation)

        self._lores_data: GeneralBytesResult = GeneralBytesResult(data=b"", condition=Condition())
        self._worker_thread: StoppableThread | None = None
        self._startup_error: str | None = None  # surfaces validation failure to test-capture

        # for debugging purposes output some information about underlying libs
        self._version_codec_info()

    def start(self):
        # Validate before spawning the thread so failures surface immediately
        # instead of looping forever in resilientservice.
        if input_ffmpeg_device is None:
            self._startup_error = "platform not supported (no dshow/avfoundation/v4l)"
            raise RuntimeError(self._startup_error)

        if not (self._config.device_identifier or "").strip():
            self._startup_error = (
                "WebcamPyav backend has empty device_identifier. "
                "Open Camera Settings, pick a webcam device from the dropdown, click Save, and restart the app. "
                "If the dropdown is empty, refresh it first. Alternatively, disable this camera entry."
            )
            raise RuntimeError(self._startup_error)

        self._startup_error = None
        super().start()

    def stop(self):
        super().stop()

    def _device_name_platform(self):
        return f"video={self._config.device_identifier}" if sys.platform == "win32" else f"{self._config.device_identifier}"

    def _wait_for_multicam_files(self) -> list[Path]:
        raise NotImplementedError("backend does not support multicam files")

    def _wait_for_still_file(self) -> Path:
        """
        for other threads to receive a hq JPEG image
        mode switches are handled internally automatically, no separate trigger necessary
        this function blocks until frame is received
        raise TimeoutError if no frame was received
        """
        with self._hires_data.condition:
            self._hires_data.request.set()

            if not self._hires_data.condition.wait(timeout=4):
                # wait returns true if timeout expired
                raise TimeoutError("timeout receiving frames")

            self._hires_data.request.clear()
            assert self._hires_data.filepath

            return self._hires_data.filepath

    def _wait_for_lores_image(self, index_subdevice: int = 0) -> bytes:
        if index_subdevice > 0:
            raise RuntimeError("streaming from subdevices > 0 is not supported on this backend.")

        self.pause_wait_for_lores_while_hires_capture()

        with self._lores_data.condition:
            if not self._lores_data.condition.wait(timeout=0.5):
                raise TimeoutError("timeout receiving frames")

            return self._lores_data.data

    def _on_configure_optimized_for_idle(self): ...

    def _on_configure_optimized_for_hq_preview(self): ...

    def _on_configure_optimized_for_hq_capture(self): ...

    def _on_configure_optimized_for_livestream_paused(self): ...

    def setup_resource(self): ...

    def teardown_resource(self): ...

    def run_service(self):
        av.logging.set_level(av.logging.ERROR)
        reformatter = VideoReformatter()

        # Build a sequence of options to try. Many webcams advertise different
        # capabilities depending on pixel format (e.g. MJPEG supports 1080p
        # while YUYV is capped at 720p). When the configured combination fails
        # we step down to a more permissive one so the backend recovers itself
        # instead of looping in the resilientservice retry.
        cfg_fmt = (self._config.input_format or "").strip()
        cfg_size = f"{self._config.cam_resolution_width}x{self._config.cam_resolution_height}"
        cfg_fps = str(self._config.cam_framerate) if self._config.cam_framerate > 0 else ""

        def _opts(fmt: str = "", size: str = "", fps: str = "") -> dict[str, str]:
            o: dict[str, str] = {}
            if fmt:
                o["input_format"] = fmt
            if size:
                o["video_size"] = size
            if fps:
                o["framerate"] = fps
            return o

        attempts: list[dict[str, str]] = []
        attempts.append(_opts(cfg_fmt, cfg_size, cfg_fps))
        if cfg_fmt:
            # Same resolution, no format — let driver negotiate. Common rescue
            # when the camera doesn't expose MJPEG at the configured resolution.
            attempts.append(_opts("", cfg_size, cfg_fps))
        # Try a universally-supported fallback resolution
        for fallback in ("1920x1080", "1280x720", "640x480"):
            if fallback != cfg_size:
                attempts.append(_opts(cfg_fmt, fallback, cfg_fps))
                if cfg_fmt:
                    attempts.append(_opts("", fallback, cfg_fps))
        # Last resort: camera defaults — no options at all
        attempts.append({})

        # Dedupe while preserving order
        seen_keys: set[tuple] = set()
        unique_attempts: list[dict[str, str]] = []
        for a in attempts:
            k = tuple(sorted(a.items()))
            if k not in seen_keys:
                seen_keys.add(k)
                unique_attempts.append(a)

        device_name = self._device_name_platform()
        input_device = None
        last_exc: Exception | None = None
        chosen: dict[str, str] = {}
        for i, opts in enumerate(unique_attempts, start=1):
            try:
                logger.info(f"open attempt {i}/{len(unique_attempts)}: device={device_name!r} options={opts}")
                input_device = av.open(device_name, format=input_ffmpeg_device, options=opts)
                chosen = opts
                logger.info(f"open attempt {i} SUCCESS with options={opts}")
                break
            except Exception as exc:
                last_exc = exc
                logger.warning(f"open attempt {i} failed ({type(exc).__name__}): {exc}")

        if input_device is None:
            assert last_exc is not None
            logger.critical(
                f"all {len(unique_attempts)} open attempts failed for device={device_name!r}. "
                f"Last error: {last_exc}. "
                "Check: (a) device name exact match — refresh dropdown in Camera Settings; "
                "(b) Windows camera privacy — Settings → Privacy → Camera → allow desktop apps; "
                "(c) device held by another process (close Windows Camera/Hello/Teams/OBS, then unplug+replug)."
            )
            raise last_exc

        # If we ended up using different options than configured, surface it so user can update settings.
        if chosen != unique_attempts[0]:
            logger.warning(
                f"Webcam opened with fallback options {chosen} instead of configured {unique_attempts[0]}. "
                f"Update Camera Settings to match (input_format='{chosen.get('input_format', '')}', "
                f"video_size='{chosen.get('video_size', 'camera default')}')."
            )

        rW = self._config.cam_resolution_width // self._config.preview_resolution_reduce_factor
        rH = self._config.cam_resolution_height // self._config.preview_resolution_reduce_factor
        # When fallback resolution differs from configured, recalc the reduced preview size
        if "video_size" in chosen and chosen["video_size"] != cfg_size:
            try:
                cw, ch = (int(x) for x in chosen["video_size"].split("x"))
                rW = cw // self._config.preview_resolution_reduce_factor
                rH = ch // self._config.preview_resolution_reduce_factor
                logger.info(f"adjusted preview size to {rW}x{rH} based on fallback resolution {chosen['video_size']}")
            except Exception:
                pass
        frame_count = 0

        with input_device:
            input_stream = input_device.streams.video[0]
            # shall speed up processing, ... lets keep an eye on this one...
            input_stream.thread_type = "AUTO"
            input_stream.thread_count = 0

            # 1 loop to spit out packet and frame information
            logger.info(f"input_device: {input_device}")
            logger.info(f"input_stream: {input_stream}")
            logger.info(f"input_stream codec: {input_stream.codec}")
            logger.info(f"input_stream pix_fmt: {input_stream.pix_fmt}")
            logger.info(f"pyav packet received: {next(input_device.demux())}")
            logger.info(f"livestream resolution: {rW}x{rH}")

            try:
                frame = next(input_device.decode(input_stream))
                logger.info(f"pyav frame received: {frame}")
                logger.info(f"frame format: {frame.format}")
            except Exception as exc:
                raise PermanentFault("Error decoding camera frame! Ensure the settings are correct (device name, fps, resolution, ...)") from exc

            codec_name = input_stream.codec.name

            for frame in input_device.decode(input_stream):
                # hires
                if self._hires_data.request.is_set():
                    self._hires_data.request.clear()

                    if codec_name == "mjpeg":
                        jpeg_bytes_hires = bytes(next(input_device.demux()))
                    elif codec_name == "rawvideo":
                        image_bytesio = io.BytesIO()
                        frame.to_image().save(image_bytesio, format="JPEG", quality=90)
                        jpeg_bytes_hires = image_bytesio.getvalue()
                    else:
                        raise PermanentFault(f"The webcam's codec {codec_name} is not supported!")

                    # only capture one pic and return to lores streaming afterwards
                    with NamedTemporaryFile(mode="wb", delete=False, dir="tmp", prefix=f"{filename_str_time()}_pyav_", suffix=".jpg") as f:
                        f.write(jpeg_bytes_hires)

                    self._hires_data.filepath = Path(f.name)
                    with self._hires_data.condition:
                        self._hires_data.condition.notify_all()

                # lores stream
                frame_count += 1
                if frame_count < self._config.frame_skip_count:
                    continue
                else:
                    frame_count = 0

                if self._config.preview_resolution_reduce_factor > 1:
                    out_frame = reformatter.reformat(frame, width=rW, height=rH, interpolation=Interpolation.BILINEAR, format="yuvj420p").to_ndarray()
                else:
                    if frame.format.name != "yuvj420p":
                        out_frame = reformatter.reformat(frame, format="yuvj420p").to_ndarray()
                    else:
                        out_frame = frame.to_ndarray()

                # compress raw YUV420p to JPEG
                jpeg_bytes = encode_jpeg_yuv_planes(
                    Y=out_frame[:rH],
                    U=out_frame.reshape(rH * 3, rW // 2)[rH * 2 : rH * 2 + rH // 2],
                    V=out_frame.reshape(rH * 3, rW // 2)[rH * 2 + rH // 2 :],
                    quality=85,
                    fastdct=True,
                )
                # Alternative approach using turbojpeg. speed is actually the same but simplejpeg comes with turbojpeg libs bundled for windows
                # jpeg_bytes = turbojpeg.encode_from_yuv(out_frame, rH, rW, quality=85, flags=TJFLAG_FASTDCT)

                with self._lores_data.condition:
                    self._lores_data.data = jpeg_bytes
                    self._lores_data.condition.notify_all()

                self._frame_tick()

                # abort streaming on shutdown so process can join and close
                if self._stop_event.is_set():
                    break

        logger.info("pyav_img_acquisition finished, exit")

    def _version_codec_info(self):
        logger.info(f"PyAv location {av.__file__}, package version {av.__version__}")
        logger.info(f"PyAv uses ffmpeg version {av.ffmpeg_version_info}")
        logger.info(f"PyAv library versions: {av.library_versions}")

        for codec in av.codecs_available:
            try:
                o_codec = Codec(codec, "w")  # choose codec for writing otherwise it's decoders
            except UnknownCodecError:
                pass
            else:
                if "264" in o_codec.name:
                    capabs = []
                    for cap in Capabilities:
                        if o_codec.capabilities & cap.value:
                            capabs.append(cap.name)

                    logger.debug(f"- {o_codec.name} | {o_codec.long_name} | Hardware: {'hardware' in capabs} | Capabilities: {capabs}")
