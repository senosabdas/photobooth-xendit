"""Printer API — list printers, status check, open preferences dialog."""

import logging
import subprocess
import sys

from fastapi import APIRouter, HTTPException

from ...utils.printer import get_printer_status, get_printers

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/printer", tags=["printer"])


@router.get("/printers")
def list_printers() -> list[str]:
    """Return installed printer names on the current system."""
    return get_printers()


@router.get("/status")
def printer_status(printer_name: str) -> dict:
    """Return current status of the given printer."""
    if not printer_name:
        return {"status": "unknown", "raw": "no printer configured"}
    try:
        status, raw = get_printer_status(printer_name)
        return {"status": status.value, "raw": str(raw)}
    except Exception as exc:
        return {"status": "unknown", "raw": str(exc)}


@router.post("/open-preferences")
def open_printer_preferences(printer_name: str) -> dict:
    """Open the Printing Preferences dialog for the given printer (Windows only).

    Launches rundll32 printui.dll non-blocking — the dialog is shown on the
    same desktop as the server process and returns immediately to the caller.
    """
    if sys.platform != "win32":
        raise HTTPException(status_code=400, detail="Printer preferences dialog is only available on Windows.")
    if not printer_name:
        raise HTTPException(status_code=400, detail="printer_name is required.")
    try:
        subprocess.Popen(
            ["rundll32", "printui.dll,PrintUIEntry", "/e", "/n", printer_name],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        logger.info(f"Opened printing preferences dialog for '{printer_name}'")
        return {"ok": True, "printer": printer_name}
    except Exception as exc:
        logger.error(f"Failed to open printer preferences for '{printer_name}': {exc}")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
