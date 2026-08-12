"""Niimbot printer keepalive service.

Background task yang mencegah Niimbot B21 Pro masuk sleep mode (lampu merah)
saat idle. Setiap interval menjalankan `niimbot_print.py --keepalive` yang
buka COM port sebentar untuk reset auto-shutdown timer di firmware.

Pakai threading.Lock per-port supaya bisa di-share dengan endpoint print
(yang sync). Endpoint print harus acquire lock yang sama via `port_lock()`
sebelum spawn subprocess ke printer COM yang sama.
"""

from __future__ import annotations

import asyncio
import logging
import subprocess
import sys
import threading
from pathlib import Path

from ..appconfig import appconfig

logger = logging.getLogger(__name__)

_NIIMBOT_SCRIPT = Path(__file__).parents[3] / "niimbot_print.py"
KEEPALIVE_INTERVAL_S = 90   # 1.5 menit — safe margin di bawah firmware default (B21 Pro ~5-15 min)
KEEPALIVE_TIMEOUT_S  = 15

_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()
_task: asyncio.Task | None = None
_last_error_port: dict[str, str] = {}  # port -> last error message (untuk dedupe log)


def port_lock(port: str) -> threading.Lock:
    """Return the shared lock for a COM port. Created on first access."""
    key = port.upper()
    with _locks_guard:
        lk = _locks.get(key)
        if lk is None:
            lk = threading.Lock()
            _locks[key] = lk
        return lk


def is_com_port(name: str) -> bool:
    """True if name looks like a serial COM port (e.g. 'COM3')."""
    if not name:
        return False
    n = name.upper()
    return n.startswith("COM") and name[3:].isdigit()


def _configured_com_ports() -> list[str]:
    """Collect unique COM ports from all config sources:
       - Global GroupPrinter slots (printer_name, printer_name_2)
       - Per-action processing.printer_name (collage, multiangle, image, animation, video, multicamera)
    """
    candidates: list[str] = [
        appconfig.printer.printer_name,
        appconfig.printer.printer_name_2,
    ]

    # Scan all action types — each has list of ConfigurationSet with .processing.printer_name
    actions = appconfig.actions
    for action_attr in ("image", "collage", "multiangle", "animation", "video", "multicamera"):
        try:
            action_list = getattr(actions, action_attr, None) or []
            for cs in action_list:
                proc = getattr(cs, "processing", None)
                if proc is not None:
                    candidates.append(getattr(proc, "printer_name", "") or "")
        except Exception as exc:  # noqa: BLE001
            logger.debug(f"keepalive scan {action_attr} failed: {exc}")

    seen: list[str] = []
    seen_upper: set[str] = set()
    for c in candidates:
        c = (c or "").strip()
        if is_com_port(c) and c.upper() not in seen_upper:
            seen.append(c)
            seen_upper.add(c.upper())
    return seen


def _run_keepalive_blocking(port: str) -> tuple[bool, str]:
    """Run keepalive subprocess for a single port. Acquires per-port lock first.

    Returns (success, message). Designed to run in a thread (asyncio.to_thread).
    """
    if not _NIIMBOT_SCRIPT.exists():
        return False, f"niimbot_print.py not found at {_NIIMBOT_SCRIPT}"

    cmd = [sys.executable, str(_NIIMBOT_SCRIPT), "--port", port, "--keepalive"]

    lk = port_lock(port)
    # Non-blocking try first so we never wedge while a long print is running.
    if not lk.acquire(blocking=False):
        return False, "port busy (print in progress) — skipped"
    try:
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=KEEPALIVE_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            return False, f"timeout after {KEEPALIVE_TIMEOUT_S}s"
        if result.returncode != 0:
            return False, (result.stderr or result.stdout or "non-zero exit").strip()
        return True, (result.stdout or "ok").strip()
    finally:
        lk.release()


async def _keepalive_loop():
    logger.info(f"Niimbot keepalive task started (interval={KEEPALIVE_INTERVAL_S}s)")
    last_ports: list[str] = []
    try:
        # Initial delay supaya gak race dgn startup
        await asyncio.sleep(10)
        while True:
            ports = _configured_com_ports()
            if ports != last_ports:
                if ports:
                    logger.info(f"Niimbot keepalive: monitoring COM ports {ports}")
                else:
                    logger.info("Niimbot keepalive: no COM ports configured (idle)")
                last_ports = ports
            for port in ports:
                try:
                    ok, msg = await asyncio.to_thread(_run_keepalive_blocking, port)
                except Exception as exc:  # noqa: BLE001
                    ok, msg = False, f"unexpected error: {exc}"
                if ok:
                    if _last_error_port.pop(port, None):
                        logger.info(f"Niimbot keepalive {port}: recovered ({msg})")
                    else:
                        logger.debug(f"Niimbot keepalive {port}: {msg}")
                else:
                    prev = _last_error_port.get(port)
                    if prev != msg:
                        logger.warning(f"Niimbot keepalive {port} failed: {msg}")
                        _last_error_port[port] = msg
                    else:
                        logger.debug(f"Niimbot keepalive {port} still failing: {msg}")
            await asyncio.sleep(KEEPALIVE_INTERVAL_S)
    except asyncio.CancelledError:
        logger.info("Niimbot keepalive task cancelled")
        raise


def start() -> None:
    """Start the background keepalive task. Idempotent."""
    global _task
    if _task is not None and not _task.done():
        return
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        logger.warning("Niimbot keepalive: no running event loop, skipping start")
        return
    _task = loop.create_task(_keepalive_loop(), name="niimbot-keepalive")


async def stop() -> None:
    """Cancel and await the background task."""
    global _task
    if _task is None:
        return
    _task.cancel()
    try:
        await _task
    except (asyncio.CancelledError, Exception):  # noqa: BLE001
        pass
    _task = None
