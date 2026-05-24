"""Generic camera test-capture endpoint for any running backend (non-Digicamcontrol)."""

import base64
import logging

from fastapi import APIRouter, HTTPException

from ...container import container

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/camera", tags=["admin", "camera"])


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
        raise HTTPException(
            503,
            f"{backend_name} (camera #{index}) is not delivering frames. Kemungkinan: "
            "(1) kamera lain (Windows Camera app, Zoom, OBS, dll) sedang pakai device — tutup dulu; "
            "(2) device name salah / berubah — buka Camera Settings, refresh dropdown, save, restart; "
            "(3) backend masih retrying setelah crash — cek log app untuk 'service crashed'.",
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
