"""Generic camera test-capture endpoint for any running backend (non-Digicamcontrol)."""

import base64
import logging
import re
import sys

from fastapi import APIRouter, HTTPException

from ...container import container

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/camera", tags=["admin", "camera"])


@router.get("/webcam-formats")
def list_webcam_formats(device: str) -> dict:
    """Probe a Windows webcam for its supported pixel formats / resolutions / framerates.

    Runs ffmpeg's `list_options=true` against the dshow device and parses the log.
    Use this when test-capture keeps failing to discover which settings your webcam
    actually advertises. Returns a flat list of {pixel_format, resolution, framerates}.
    """
    if sys.platform != "win32":
        raise HTTPException(400, "webcam-formats probing is only implemented for Windows (dshow).")
    if not device.strip():
        raise HTTPException(400, "device parameter required (the exact name from /enumerate/usbcameras).")

    try:
        import av
        import av.logging
    except ImportError:
        raise HTTPException(500, "PyAV not installed.")

    captured: list[str] = []

    def _cb(level, prefix, msg):
        captured.append(msg)

    old_level = av.logging.get_level()
    try:
        av.logging.set_libav_level(av.logging.INFO)
        try:
            av.logging.set_log_callback(_cb)
        except AttributeError:
            getattr(av.logging, "set_callback", lambda _c: None)(_cb)
        try:
            av.open(f"video={device}", format="dshow", options={"list_options": "true"})
        except Exception:
            pass  # expected — list_options never opens successfully
    finally:
        try:
            av.logging.restore_default_callback()
        except Exception:
            pass
        try:
            av.logging.set_libav_level(old_level)
        except Exception:
            pass

    # Example ffmpeg dshow output we parse:
    #   [dshow @ 0x...]   pixel_format=yuyv422  min s=640x480 fps=30 max s=640x480 fps=30
    #   [dshow @ 0x...]   pixel_format=mjpeg  min s=1920x1080 fps=30 max s=1920x1080 fps=30
    #   [dshow @ 0x...]   vcodec=h264  min s=1920x1080 fps=30 max s=1920x1080 fps=30
    pat = re.compile(
        r"(?:pixel_format|vcodec)=(\S+)\s+min s=(\d+x\d+)\s+fps=([\d.]+)\s+max s=(\d+x\d+)\s+fps=([\d.]+)"
    )
    raw_text = "\n".join(line for chunk in captured for line in chunk.splitlines())
    formats: list[dict] = []
    seen: set[tuple] = set()
    for line in raw_text.splitlines():
        m = pat.search(line)
        if not m:
            continue
        fmt, smin, fmin, smax, fmax = m.groups()
        key = (fmt, smin, smax, fmin, fmax)
        if key in seen:
            continue
        seen.add(key)
        formats.append({
            "pixel_format": fmt,
            "resolution_min": smin,
            "resolution_max": smax,
            "framerate_min": float(fmin),
            "framerate_max": float(fmax),
        })

    return {
        "device": device,
        "formats": formats,
        "count": len(formats),
        "raw_log": raw_text if not formats else None,
    }


@router.post("/test-capture")
def test_capture(index: int = 0) -> dict:
    """Capture one still from the running backend at the given index.

    Notes:
    - Uses the *currently running* backend, so any unsaved Camera Settings
      changes won't apply until the user saves and restarts the app.
    - Returns the same shape as /api/admin/digicam/test-capture.
    """
    acq = container.acquisition_service
    backends = getattr(acq, "_backends", None) or []
    if index < 0 or index >= len(backends):
        raise HTTPException(
            400,
            f"Camera #{index} is not running ({len(backends)} backend(s) active). "
            "Pastikan kamera ini di-enable di Camera Settings, lalu Save dan restart app.",
        )

    backend = backends[index]
    # Pre-flight: backend's frame loop must be actively iterating. If not, _wait_for_still_file
    # will just hang for timeout × retries, which surfaces as a useless 'finally failed' error.
    if not backend.is_running():
        backend_name = type(backend).__name__
        startup_err = getattr(backend, "_startup_error", None)
        if startup_err:
            # Validation failure during start() — surface the exact reason
            raise HTTPException(
                503,
                f"{backend_name} (camera #{index}) tidak start. Alasan: {startup_err}",
            )
        raise HTTPException(
            503,
            f"{backend_name} (camera #{index}) is not delivering frames. Kemungkinan: "
            "(1) kamera lain (Windows Camera app, Zoom, OBS, dll) sedang pakai device — tutup dulu; "
            "(2) device name salah / berubah — buka Camera Settings, refresh dropdown, save, restart; "
            "(3) resolusi atau format tidak didukung kamera — coba turunkan resolusi (misal 1920×1080) "
            "atau kosongkan field 'input_format' di Camera Settings lalu restart; "
            "(4) backend masih retrying setelah crash — cek log app untuk 'service crashed'.",
        )

    try:
        filepath = acq.wait_for_still_file_from_index(index)
    except Exception as exc:
        logger.exception(exc)
        raise HTTPException(500, f"Capture failed: {exc}") from exc

    try:
        data = filepath.read_bytes()
    except Exception as exc:
        raise HTTPException(500, f"Captured file unreadable: {exc}") from exc

    b64 = base64.b64encode(data).decode("ascii")
    return {
        "ok": True,
        "filename": filepath.name,
        "size": len(data),
        "data_url": f"data:image/jpeg;base64,{b64}",
    }
