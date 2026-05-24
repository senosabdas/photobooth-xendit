"""Live control of digiCamControl camera settings — ISO, shutter, aperture, quality, test capture."""

import base64
import logging
import subprocess
import tempfile
import time
import urllib.parse
from pathlib import Path
from typing import Literal

import requests
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ...appconfig import appconfig

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/digicam", tags=["admin", "digicam"])

# Camera properties exposed for live control
PROPS = {
    "iso": "camera.isonumber",
    "shutter": "camera.shutterspeed",
    "aperture": "camera.aperture",
    "quality": "camera.compressionsetting",
    "whitebalance": "camera.whitebalance",
    "exposurecomp": "camera.exposurecompensation",
    "focusmode": "camera.focusmode",
    "drive": "camera.drive_mode",
}


def _get_digicam_url() -> str:
    """Find Digicamcontrol backend's base_url from active config."""
    for backend in appconfig.backends.group_backends:
        cfg = backend.backend_config
        if getattr(cfg, "backend_type", None) == "Digicamcontrol":
            return cfg.base_url
    raise HTTPException(400, "No Digicamcontrol backend configured in Camera Settings.")


def _get_remotecmd_path() -> str:
    for backend in appconfig.backends.group_backends:
        cfg = backend.backend_config
        if getattr(cfg, "backend_type", None) == "Digicamcontrol":
            return getattr(cfg, "remotecmd_path", "").strip()
    return ""


def _slc_get(base_url: str, prop: str) -> str:
    r = requests.get(f"{base_url}/?slc=get&param1={prop}&param2=", timeout=5)
    r.raise_for_status()
    return r.text.strip()


def _slc_list(base_url: str, prop: str) -> list[str]:
    r = requests.get(f"{base_url}/?slc=list&param1={prop}&param2=", timeout=5)
    r.raise_for_status()
    text = r.text.strip()
    if not text or text in ("-", "?"):
        return []
    # Response format: one value per line OR comma/semicolon separated
    if "\n" in text:
        return [v.strip() for v in text.splitlines() if v.strip()]
    if ";" in text:
        return [v.strip() for v in text.split(";") if v.strip()]
    return [text]


def _slc_set(base_url: str, prop: str, value: str) -> str:
    encoded = urllib.parse.quote(value, safe="")
    r = requests.get(f"{base_url}/?slc=set&param1={prop}&param2={encoded}", timeout=8)
    r.raise_for_status()
    return r.text.strip()


@router.get("/info")
def get_camera_info() -> dict:
    """Return current + available values for all controllable camera properties."""
    base_url = _get_digicam_url()
    info: dict = {"connected": False, "props": {}}

    try:
        # quick connection test
        r = requests.get(f"{base_url}/", timeout=2)
        info["connected"] = r.status_code == 200
    except Exception as exc:
        info["error"] = f"digiCamControl not reachable at {base_url}: {exc}"
        return info

    for key, prop in PROPS.items():
        try:
            current = _slc_get(base_url, prop)
            available = _slc_list(base_url, prop)
            info["props"][key] = {"current": current, "available": available}
        except Exception as exc:
            info["props"][key] = {"current": "", "available": [], "error": str(exc)}

    return info


class SetPropRequest(BaseModel):
    key: Literal["iso", "shutter", "aperture", "quality", "whitebalance", "exposurecomp", "focusmode", "drive"]
    value: str


@router.post("/set")
def set_camera_prop(req: SetPropRequest) -> dict:
    """Set a single camera property."""
    base_url = _get_digicam_url()
    prop = PROPS[req.key]
    try:
        result = _slc_set(base_url, prop, req.value)
        if result.lower() not in ("ok", ""):
            raise HTTPException(400, f"digiCamControl rejected value: {result}")
        return {"ok": True, "key": req.key, "value": req.value, "result": result}
    except requests.RequestException as exc:
        raise HTTPException(500, f"failed to reach digiCamControl: {exc}") from exc


CANON_ERROR_HINTS = {
    "8D01": "Autofocus gagal lock — pakai mode MF (manual focus) atau coba 'No AF Capture' = ON",
    "8D03": "Mirror lock-up aktif — matikan di menu kamera",
    "8D04": "Sensor sedang cleaning — tunggu beberapa detik",
    "8D05": "Silent shooting mode — matikan di menu kamera",
    "8D06": "Tidak ada memory card — pasang card atau enable 'Release shutter w/o card'",
    "8D07": "ERROR PADA CARD — coba: (1) cabut + pasang ulang card, (2) format card di kamera (Menu → Format), (3) ganti card lain, atau (4) enable 'Release shutter w/o card'",
    "8D08": "Card write-protected — geser switch di card ke posisi unlock",
    "8D0A": "Flash sedang charging — tunggu atau matikan flash",
    "8D0B": "Tidak ada lensa terdeteksi — pasang lensa dengan benar",
    "8D0C": "Mode kamera tidak support remote capture — set ke P/Av/Tv/M, bukan Auto/Scene/Movie",
}


def _parse_canon_error(stdout: str) -> str:
    """Extract Canon error code and return human-readable hint."""
    import re
    m = re.search(r"Canon error code:\s*([0-9A-Fa-f]{4})", stdout)
    if m:
        code = m.group(1).upper()
        hint = CANON_ERROR_HINTS.get(code, "")
        return f"Canon error {code}" + (f" — {hint}" if hint else "")
    m = re.search(r"message:\s*(.+?)(?:\r|\n|;|$)", stdout, re.IGNORECASE)
    if m:
        return m.group(1).strip()
    return stdout


@router.post("/test-capture")
def test_capture() -> dict:
    """Capture and find result via session.json polling (works for any save mode)."""
    base_url = _get_digicam_url()
    tmp_dir = Path(tempfile.gettempdir()) / "photobooth_dcc_test"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    # Snapshot session before capture
    files_before_ids: set = set()
    try:
        r = requests.get(f"{base_url}/session.json", timeout=5)
        r.raise_for_status()
        sdata = r.json()
        files_before_ids = {f.get("Id") for f in sdata.get("Files", [])}
    except Exception:
        pass

    # Trigger capture
    try:
        r = requests.get(f"{base_url}/?slc=capturenoaf&param1=&param2=", timeout=15)
        r.raise_for_status()
        response_text = r.text.strip()
    except Exception as exc:
        raise HTTPException(500, f"Capture command failed: {exc}")

    if response_text.lower() not in ("ok", ""):
        hint = _parse_canon_error(response_text)
        raise HTTPException(400, f"Camera rejected capture: {hint}")

    # Poll session.json for new file
    captured = None
    for _ in range(50):
        time.sleep(0.4)
        try:
            r = requests.get(f"{base_url}/session.json", timeout=5)
            r.raise_for_status()
            sdata = r.json()
            new_files = [f for f in sdata.get("Files", []) if f.get("Id") not in files_before_ids]
            if new_files:
                newest = max(new_files, key=lambda f: f.get("FileDate", ""))
                file_path = newest.get("FileName", "")
                if file_path and Path(file_path).exists() and Path(file_path).stat().st_size >= 1024:
                    captured = Path(file_path)
                    break
                # File listed but not yet readable — try /image/ fallback
                basename = newest.get("Name") or Path(file_path).name
                try:
                    r = requests.get(f"{base_url}/image/{urllib.parse.quote(basename, safe='')}", timeout=20)
                    if r.status_code == 200 and r.content and len(r.content) >= 1024:
                        out = tmp_dir / f"test_{int(time.time()*1000)}_{basename}"
                        out.write_bytes(r.content)
                        captured = out
                        break
                except Exception:
                    pass
        except Exception:
            pass

    if not captured:
        raise HTTPException(500, "Capture OK but no new file appeared in session.json after 20s")

    data = captured.read_bytes()
    b64 = base64.b64encode(data).decode("ascii")
    return {
        "ok": True,
        "filename": captured.name,
        "size": len(data),
        "data_url": f"data:image/jpeg;base64,{b64}",
    }
