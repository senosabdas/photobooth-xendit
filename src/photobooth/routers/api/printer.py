"""Printer API — list printers, status check, open preferences dialog, test print."""

import logging
import subprocess
import sys
import tempfile
import uuid as _uuid
from datetime import datetime
from pathlib import Path

_NIIMBOT_SCRIPT = Path(__file__).parents[4] / "niimbot_print.py"
_DOTS_PER_MM = 300 / 25.4  # Niimbot B21 Pro is always 300 DPI

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from ...database.database import engine
from ...database.models import Mediaitem
from ...services.niimbot_keepalive import port_lock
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
    # COM ports are Niimbot serial printers — not Windows print queues, skip queue check
    if printer_name.upper().startswith("COM") and printer_name[3:].isdigit():
        return {"status": "ok", "raw": "Niimbot serial printer"}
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


@router.post("/test-print")
def test_print(
    printer_name: str,
    copies: int = 1,
    canvas_width: int = 1800,
    canvas_height: int = 1200,
    layout_name: str = "Test",
) -> dict:
    """Generate a test page image and send it to the printer using the printer's
    saved DevMode (paper size, orientation, DPI from Printing Preferences).

    On Windows this uses win32print + PIL.ImageWin — no popup window.
    On Linux/macOS this uses the `lp` command.
    """
    if not printer_name:
        raise HTTPException(status_code=400, detail="printer_name is required.")
    copies = max(1, min(copies, 99))
    canvas_width  = max(100, min(canvas_width,  9000))
    canvas_height = max(100, min(canvas_height, 9000))

    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        raise HTTPException(status_code=500, detail="Pillow is not installed.")

    # ── Build test page ────────────────────────────────────────────
    img  = Image.new("RGB", (canvas_width, canvas_height), "#ffffff")
    draw = ImageDraw.Draw(img)
    cx, cy = canvas_width // 2, canvas_height // 2

    def _font(name: str, size: int):
        for candidate in [name, "arial.ttf", "DejaVuSans.ttf"]:
            try:
                return ImageFont.truetype(candidate, max(8, size))
            except Exception:
                pass
        return ImageFont.load_default()

    f_big = _font("arialbd.ttf", canvas_height // 7)
    f_mid = _font("arial.ttf",   canvas_height // 16)
    f_sm  = _font("arial.ttf",   canvas_height // 26)

    m = canvas_height // 12  # margin unit

    draw.text((cx, cy - m * 2),   "TEST PRINT",                                     fill="#1a1a2e", font=f_big, anchor="mm")
    draw.text((cx, cy),            layout_name,                                      fill="#444444", font=f_mid, anchor="mm")
    draw.text((cx, cy + m),        printer_name,                                     fill="#2563eb", font=f_sm,  anchor="mm")
    draw.text((cx, cy + m * 1.7),  f"{canvas_width} × {canvas_height} px  •  {copies} salinan", fill="#888888", font=f_sm, anchor="mm")
    draw.text((cx, cy + m * 2.4),  datetime.now().strftime("%Y-%m-%d %H:%M:%S"),    fill="#aaaaaa", font=f_sm,  anchor="mm")

    bw = max(6, canvas_width // 80)
    draw.rectangle([bw, bw, canvas_width - bw - 1, canvas_height - bw - 1], outline="#dddddd", width=bw)

    # ── Save to temp file ──────────────────────────────────────────
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
        tmp = Path(f.name)
    try:
        img.save(str(tmp), "PNG")
        logger.info(f"Test print: generated {canvas_width}×{canvas_height} image at {tmp}")

        if sys.platform == "win32":
            _print_windows(printer_name, tmp, copies)
        else:
            _print_linux(printer_name, tmp, copies)

        logger.info(f"Test print sent to '{printer_name}' ({copies} cop(ies))")
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"Test print failed: {exc}")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    finally:
        tmp.unlink(missing_ok=True)

    return {"ok": True, "printer": printer_name, "copies": copies}


def _print_windows(printer_name: str, image_path: Path, copies: int) -> None:
    """Print image via win32print + PIL.ImageWin — uses the printer's saved DevMode
    (paper size, orientation, DPI from the Printing Preferences dialog)."""
    try:
        import win32print
        import win32ui
        from PIL import Image
        from PIL.ImageWin import Dib
    except ImportError as exc:
        raise RuntimeError("pywin32 is required for printing on Windows. Install it with: pip install pywin32") from exc

    hdc = win32ui.CreateDC()
    hdc.CreatePrinterDC(printer_name)

    # Printable area in printer pixels (honours paper size + margins from DevMode)
    pw = hdc.GetDeviceCaps(110)  # HORZRES
    ph = hdc.GetDeviceCaps(111)  # VERTRES

    img     = Image.open(image_path).convert("RGB")
    iw, ih  = img.size
    scale   = min(pw / iw, ph / ih)
    nw, nh  = int(iw * scale), int(ih * scale)
    ox, oy  = (pw - nw) // 2, (ph - nh) // 2

    resized = img.resize((nw, nh), Image.LANCZOS)
    dib     = Dib(resized)

    for _ in range(copies):
        hdc.StartDoc("Photobooth Test Print")
        hdc.StartPage()
        dib.draw(hdc.GetHandleOutput(), (ox, oy, ox + nw, oy + nh))
        hdc.EndPage()

    hdc.EndDoc()
    hdc.DeleteDC()


def _print_linux(printer_name: str, image_path: Path, copies: int) -> None:
    result = subprocess.run(
        ["lp", "-d", printer_name, "-n", str(copies), str(image_path)],
        capture_output=True,
        timeout=15,
    )
    if result.returncode != 0:
        raise RuntimeError(f"lp failed: {result.stderr.decode(errors='replace')}")


@router.post("/test-niimbot")
def test_niimbot_print(
    printer_name: str,
    copies: int = 1,
    width_mm: float = 50.0,
    height_mm: float = 30.0,
    frame_file: str = "",
) -> dict:
    """Send a test label to a Niimbot printer via COM port using niimbot_print.py.

    If frame_file is provided (relative path inside userdata/) the frame image is printed
    at the given dimensions. Otherwise a built-in text label is generated.
    """
    if not printer_name:
        raise HTTPException(status_code=400, detail="printer_name (COM port) is required.")
    if not _NIIMBOT_SCRIPT.exists():
        raise HTTPException(status_code=500, detail=f"niimbot_print.py not found at {_NIIMBOT_SCRIPT}")

    copies   = max(1, min(copies, 99))
    width_mm  = max(5.0, min(width_mm,  300.0))
    height_mm = max(5.0, min(height_mm, 300.0))

    base  = [sys.executable, str(_NIIMBOT_SCRIPT)]
    flags = ["--port", printer_name, "--copies", str(copies),
             "--width", str(round(width_mm, 1)), "--height", str(round(height_mm, 1))]

    # Resolve frame_file — must be a real file inside userdata/
    cmd = None
    if frame_file:
        fp       = (Path.cwd() / frame_file).resolve()
        userdata = (Path.cwd() / "userdata").resolve()
        if fp.is_file() and fp.is_relative_to(userdata):
            cmd = base + [str(fp)] + flags + ["--fit", "contain"]
            logger.info(f"Niimbot test print: using image {fp}")

    if cmd is None:
        cmd = base + flags + ["--test"]

    try:
        with port_lock(printer_name):
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if result.returncode != 0:
            raise HTTPException(status_code=500, detail=(result.stderr or result.stdout or "Print failed").strip())
        logger.info(f"Niimbot test print sent to {printer_name}: {result.stdout.strip()}")
        return {"ok": True, "printer": printer_name, "output": result.stdout.strip()}
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=504, detail="Print timed out after 60 s.")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/niimbot-from-mediaitem")
def niimbot_print_from_mediaitem(
    mediaitem_id: str,
    copies: int = 0,  # 0 = use layout's print_copies default
) -> dict:
    """Print a mediaitem via Niimbot using the per-layout settings stored in its pipeline_config.

    Reads printer_name, print_copies, canvas_width, canvas_height from the mediaitem's
    pipeline_config (set at capture time from the collage layout). Converts canvas pixels
    to mm assuming 300 DPI (Niimbot B21 Pro native resolution).

    Called by the share command: curl -s -f -X POST
      "http://localhost:8000/api/printer/niimbot-from-mediaitem?mediaitem_id={identifier}&copies={copies}"
    """
    if not _NIIMBOT_SCRIPT.exists():
        raise HTTPException(status_code=500, detail=f"niimbot_print.py not found at {_NIIMBOT_SCRIPT}")

    # ── Lookup mediaitem in DB ────────────────────────────────────────
    try:
        mid = _uuid.UUID(mediaitem_id)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid mediaitem_id: {mediaitem_id!r}")

    with Session(engine) as session:
        item = session.get(Mediaitem, mid)

    if not item:
        raise HTTPException(status_code=404, detail=f"Mediaitem {mediaitem_id} not found")

    # ── Read per-layout Niimbot settings from pipeline_config ─────────
    cfg = item.pipeline_config or {}
    printer_name  = (cfg.get("printer_name") or "").strip()
    layout_copies = max(1, int(cfg.get("print_copies") or 1))
    canvas_w      = int(cfg.get("canvas_width")  or 591)
    canvas_h      = int(cfg.get("canvas_height") or 354)

    if not printer_name:
        raise HTTPException(status_code=400, detail="Layout has no printer_name configured. Set it in Layout Editor → Printer section.")

    # Only COM ports are Niimbot (serial) printers
    pn_upper = printer_name.upper()
    if not (pn_upper.startswith("COM") and printer_name[3:].isdigit()):
        raise HTTPException(status_code=400, detail=f"Layout printer '{printer_name}' is not a Niimbot COM port.")

    # ── Compute label dimensions from canvas (300 DPI = Niimbot native) ─
    width_mm  = round(canvas_w / _DOTS_PER_MM, 1)
    height_mm = round(canvas_h / _DOTS_PER_MM, 1)

    # ── Resolve copies: caller wins if > 0, else use layout default ───
    actual_copies = max(1, min(copies, 99)) if copies > 0 else layout_copies

    logger.info(
        f"Niimbot print mediaitem={mediaitem_id} printer={printer_name} "
        f"size={width_mm}x{height_mm}mm copies={actual_copies} file={item.processed}"
    )

    # ── Call niimbot_print.py ─────────────────────────────────────────
    cmd = [
        sys.executable, str(_NIIMBOT_SCRIPT),
        str(item.processed),
        "--port",   printer_name,
        "--copies", str(actual_copies),
        "--width",  str(width_mm),
        "--height", str(height_mm),
        "--fit",    "contain",
    ]

    try:
        with port_lock(printer_name):
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
        if result.returncode != 0:
            raise HTTPException(status_code=500, detail=(result.stderr or result.stdout or "Print failed").strip())
        logger.info(f"Niimbot print done: {result.stdout.strip()}")
        return {
            "ok": True,
            "printer": printer_name,
            "copies": actual_copies,
            "size_mm": f"{width_mm}x{height_mm}",
        }
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=504, detail="Print timed out after 90 s.")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
