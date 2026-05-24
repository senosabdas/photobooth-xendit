import logging
import sys
from glob import glob
from pathlib import Path

import requests
from fastapi import APIRouter

from ... import USERDATA_PATH
from ...appconfig import appconfig
from ...utils.enumerate import rclone_remotes, serial_ports, webcameras
from ...utils.printer import get_printers
from ...utils.helper import filenames_sanitize

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/enumerate", tags=["admin", "enumerate"])


@router.get("/serialports")
def api_get_serial_ports() -> list[str]:
    return serial_ports()


@router.get("/usbcameras")
def api_get_usbcameras() -> list[str]:
    return webcameras()


@router.get("/userfiles")
def get_search(q: str = "") -> list[str]:
    search_pattern = f"*{q}*" if q else ""
    sanitized_input = filenames_sanitize(f"{USERDATA_PATH}**/{search_pattern}").relative_to(Path.cwd())

    return [result for result in sorted(glob(str(sanitized_input), recursive=True)) if Path(result).is_file()]


@router.get("/printers")
def api_get_printers() -> list[str]:
    return get_printers()


@router.get("/rclone_remotes")
def api_get_rclone_remotes() -> list[str]:
    remotes = [f"{r}:" for r in rclone_remotes()]
    return ["C:\\" if sys.platform == "win32" else "/"] + remotes


@router.get("/event_folders")
def api_get_event_folders() -> list[str]:
    """List existing event folder slugs under ./media/events/."""
    events_path = Path("./media/events").resolve()
    if not events_path.exists() or not events_path.is_dir():
        return []
    return sorted([p.name for p in events_path.iterdir() if p.is_dir()])


@router.get("/digicams")
def api_get_digicams() -> list[str]:
    """Enumerate DSLRs connected to digiCamControl.

    Hits `?slc=list&param1=cameras&param2=` on the first configured Digicamcontrol
    backend (or the default 127.0.0.1:5513 if none configured). Returns the raw
    lines from the response — typically serial numbers, one per line. Used by the
    camera-settings UI to populate the DSLR Device dropdown for multi-camera setups.
    """
    base_url = "http://127.0.0.1:5513"
    try:
        for gb in appconfig.backends.group_backends:
            bc = gb.backend_config
            if getattr(bc, "backend_type", "") == "Digicamcontrol":
                base_url = bc.base_url
                break
    except Exception as exc:
        logger.debug(f"could not read configured digicam base_url, using default: {exc}")

    try:
        r = requests.get(f"{base_url}/?slc=list&param1=cameras&param2=", timeout=3)
        r.raise_for_status()
        text = r.text.strip()
        lines = [line.strip().lstrip(",").strip() for line in text.splitlines() if line.strip()]
        return [line for line in lines if line]
    except Exception as exc:
        logger.warning(f"could not enumerate digicams from {base_url}: {exc}")
        return []
