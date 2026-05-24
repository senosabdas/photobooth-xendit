import logging
import re
import subprocess
import sys
from pathlib import Path
from threading import Lock

import serial.tools.list_ports
from rclone_api.api import RcloneApi

logger = logging.getLogger(__name__)

enumerate_lock = Lock()  # only one enumeration at the same time to avoid HW access issues


def serial_ports() -> list[str]:
    with enumerate_lock:
        ports = serial.tools.list_ports.comports()
        logger.info(f"found serial ports: {[f'{port.device}: {port.description}' for port in ports]}")
        pyserial_ports = [port.device for port in sorted(ports)]

        # if avail on linux, add also by-id paths to the list for convenience.
        serial_byid_paths = []
        try:
            serial_byid_paths = [str(path) for path in sorted(Path("/dev/serial/by-id/").glob("*"))]
            logger.info(f"found serial by-id ports: {serial_byid_paths}")
        except Exception:
            pass

        return serial_byid_paths + pyserial_ports


def webcameras() -> list[str]:
    def _webcameras_linux() -> list[str]:
        devices: list[str] = []

        try:
            device_paths = Path("/dev/v4l/by-id/").glob("*")
            return [str(path) for path in sorted(device_paths)]

        except Exception as exc:
            logger.warning(f"error enumerating webcams: {exc}")

        logger.info(f"found webcameras: {[f'{device}' for device in devices]}")

        return devices

    def _webcameras_windows_dshow() -> list[str]:
        """Enumerate via FFmpeg's dshow listing — returns the exact device names
        DirectShow expects, which is what `av.open("video=<name>", format="dshow")`
        needs. This is the source of truth on Windows.
        """
        try:
            import av  # type: ignore
            import av.logging  # type: ignore
        except ImportError:
            return []

        captured: list[str] = []

        def _cb(level, prefix, msg):  # ffmpeg log callback
            captured.append(msg)

        old_level = av.logging.get_level()
        try:
            av.logging.set_libav_level(av.logging.INFO)
            try:
                av.logging.set_log_callback(_cb)
            except AttributeError:
                # older PyAV exposed it as set_callback
                getattr(av.logging, "set_callback", lambda _c: None)(_cb)
            try:
                # `dummy` will fail to open; ffmpeg prints the device list as a side-effect.
                av.open("dummy", format="dshow", options={"list_devices": "true"})
            except Exception:
                pass  # expected
        finally:
            try:
                av.logging.restore_default_callback()
            except Exception:
                pass
            try:
                av.logging.set_libav_level(old_level)
            except Exception:
                pass

        devices: list[str] = []
        seen = set()
        # ffmpeg output formats observed across versions:
        #   [dshow @ 0x...]  "Logitech BRIO" (video)
        #   [dshow @ 0x...]  "Logitech BRIO"
        # We only want video devices, so prefer the (video) marker when present.
        # Strategy: collect all quoted names that aren't followed by "(audio)".
        for raw in captured:
            for line in raw.splitlines():
                if "(audio)" in line.lower():
                    continue
                m = re.search(r'"([^"]+)"', line)
                if not m:
                    continue
                name = m.group(1).strip()
                if not name or name.lower().endswith("@device_pnp_") or name in seen:
                    continue
                seen.add(name)
                devices.append(name)
        return devices

    def _webcameras_windows_pnp() -> list[str]:
        """Fallback: widened PowerShell PnP query. Names here may NOT match what
        DirectShow expects — kept as a fallback so the dropdown isn't empty.
        """
        pwsh = r"""
        $cls = @("Camera","Image","MEDIA")
        $pnpdevs = Get-PnpDevice -Status OK |
            Where-Object { $cls -contains $_.Class -or $_.FriendlyName -match "Camera|Webcam|Video|UVC" } |
            Select-Object -ExpandProperty FriendlyName
        $cimdevs = Get-CimInstance Win32_PnPEntity |
            Where-Object { $_.Name -match "Camera|Webcam|Video|UVC" -or $_.Caption -match "Camera|Webcam|Video|UVC" } |
            Select-Object -ExpandProperty Name

        ($pnpdevs + $cimdevs) |
            Where-Object { $_ -and -not ($_ -match "audio|microphone|sound") } |
            Sort-Object -Unique |
            Out-String -Stream
        """
        try:
            result = subprocess.run(
                ["powershell", "-NoProfile", "-Command", pwsh],
                capture_output=True,
                text=True,
                check=True,
            )
        except Exception as exc:
            logger.warning(f"PnP webcam enumeration failed: {exc}")
            return []
        return [line.strip() for line in result.stdout.splitlines() if line.strip()]

    def _webcameras_windows() -> list[str]:
        # Primary: DirectShow (returns the exact names the backend will use)
        dshow = _webcameras_windows_dshow()
        # Fallback / supplement: PnP (in case dshow returns nothing)
        pnp = _webcameras_windows_pnp() if not dshow else []

        merged: list[str] = []
        seen: set[str] = set()
        for name in dshow + pnp:
            if name and name not in seen:
                seen.add(name)
                merged.append(name)

        logger.info(f"found webcameras (dshow={len(dshow)}, pnp_fallback={len(pnp)}): {merged}")
        return merged

    def _webcameras_darwin() -> list[str]:
        result = subprocess.run(["system_profiler", "SPCameraDataType"], capture_output=True, text=True)

        # Match lines with exactly 4 spaces, ending with a colon, with no additional colons inside
        camera_names: list[str] = re.findall(r"^\s{4}([^\n:]+):\s*$", result.stdout, re.MULTILINE)
        return [name.strip() for name in camera_names]

    with enumerate_lock:
        if sys.platform == "win32":
            return _webcameras_windows()
        elif sys.platform == "linux":
            return _webcameras_linux()
        elif sys.platform == "darwin":
            return _webcameras_darwin()
        else:
            raise OSError("platform not supported to enumerate")


def dslr_gphoto2() -> list[int]:
    with enumerate_lock:
        available_indexes: list[int] = []

        try:
            import gphoto2 as gp  # type: ignore
        except ImportError as exc:
            raise RuntimeError("cannot enumerate gphoto2 cameras because not supported by platform or not installed.") from exc

        camera_list = gp.Camera.autodetect()  # pyright: ignore [reportAttributeAccessIssue]
        if len(camera_list) == 0:
            logger.info("no camera detected")
            return []

        for index, (name, addr) in enumerate(camera_list.items()):
            available_indexes.append(index)
            logger.info(f"found camera - {index}:  {addr}  {name}")

        return available_indexes


def rclone_remotes() -> list[str]:
    with enumerate_lock:
        rclone_api = RcloneApi(bind="localhost:5574")
        rclone_api.start()
        remotes = rclone_api.config_listremotes().remotes
        rclone_api.stop()
        logger.info(f"got remotes: {remotes}")

        return remotes
