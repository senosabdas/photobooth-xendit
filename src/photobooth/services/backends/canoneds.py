"""
Canon EDSDK backend for photobooth-app (Windows 64-bit, USB).

Connects directly to Canon DSLR/mirrorless via USB using Canon's official
EOS Digital SDK, bypassing digiCamControl entirely.

Tested with: Canon EOS 1300D, Canon EOS M50 Mark II
"""
import ctypes
import logging
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from threading import Condition, Event

from ..config.groups.cameras import GroupCameraCanonEds
from . import edsdk_wrapper as eds
from .abstractbackend import AbstractBackend, GeneralBytesResult

logger = logging.getLogger(__name__)


class CanonedsBackend(AbstractBackend):
    def __init__(self, config: GroupCameraCanonEds):
        self._config = config
        super().__init__(orientation=config.orientation)

        self._lores_data: GeneralBytesResult = GeneralBytesResult(data=b"", condition=Condition())
        self._camera: ctypes.c_void_p = ctypes.c_void_p(None)
        self._evf_active: bool = False
        self._transfer_event: Event = Event()
        self._transfer_diritem: ctypes.c_void_p = ctypes.c_void_p(None)
        self._camera_shutdown: Event = Event()

        # Callback objects must stay alive for the duration of the session
        self._obj_handler = eds.EdsObjectEventHandler(self._on_object_event)
        self._state_handler = eds.EdsStateEventHandler(self._on_state_event)

    # ------------------------------------------------------------------ public

    def start(self):
        super().start()

    def stop(self):
        super().stop()

    def _wait_for_multicam_files(self) -> list[Path]:
        raise NotImplementedError("CanonEDS backend does not support multicam files")

    def _wait_for_still_file(self) -> Path:
        with self._hires_data.condition:
            self._hires_data.request.set()
            timeout = self._config.capture_timeout_s + 10
            if not self._hires_data.condition.wait(timeout=timeout):
                self._hires_data.request.clear()
                raise TimeoutError(f"timeout waiting for capture ({timeout}s)")
            if not self._hires_data.filepath:
                raise RuntimeError("capture completed but no file path was set — check logs")
            return self._hires_data.filepath

    def _wait_for_lores_image(self, index_subdevice: int = 0) -> bytes:
        if index_subdevice > 0:
            raise RuntimeError("subdevice index > 0 not supported on CanonEDS backend")
        self.pause_wait_for_lores_while_hires_capture()
        with self._lores_data.condition:
            if not self._lores_data.condition.wait(timeout=1.0):
                raise TimeoutError("timeout receiving EVF frame")
            return self._lores_data.data

    def _on_configure_optimized_for_hq_capture(self): ...
    def _on_configure_optimized_for_hq_preview(self): ...
    def _on_configure_optimized_for_idle(self): ...
    def _on_configure_optimized_for_livestream_paused(self): ...

    # ---------------------------------------------------------------- callbacks

    def _on_object_event(self, event: int, obj_ref: int, context) -> int:
        if event == eds.kEdsObjectEvent_DirItemRequestTransfer:
            if obj_ref:
                eds.EdsRetain(ctypes.c_void_p(obj_ref))
                self._transfer_diritem = ctypes.c_void_p(obj_ref)
            self._transfer_event.set()
        return eds.EDS_ERR_OK

    def _on_state_event(self, event: int, data: int, context) -> int:
        if event == eds.kEdsStateEvent_Shutdown:
            logger.warning("Camera sent Shutdown event — USB disconnected?")
            self._camera_shutdown.set()
        elif event == eds.kEdsStateEvent_CaptureError:
            logger.error(f"Camera reported CaptureError (data=0x{data:08X})")
        return eds.EDS_ERR_OK

    # -------------------------------------------------------------- EVF helpers

    def _evf_start(self):
        val = ctypes.c_uint32(eds.kEdsEvfOutputDevice_PC)
        err = eds.EdsSetPropertyData(
            self._camera, eds.kEdsPropID_Evf_OutputDevice, 0,
            ctypes.sizeof(val), ctypes.byref(val),
        )
        if err != eds.EDS_ERR_OK:
            logger.warning(f"EVF start failed: 0x{err:08X}")
        else:
            self._evf_active = True
            logger.debug("EVF liveview started (PC output)")

    def _evf_stop(self):
        val = ctypes.c_uint32(0)
        err = eds.EdsSetPropertyData(
            self._camera, eds.kEdsPropID_Evf_OutputDevice, 0,
            ctypes.sizeof(val), ctypes.byref(val),
        )
        if err != eds.EDS_ERR_OK:
            logger.warning(f"EVF stop failed: 0x{err:08X}")
        self._evf_active = False
        logger.debug("EVF liveview stopped")

    def _download_evf_frame(self) -> bytes | None:
        stream_ref = ctypes.c_void_p()
        evf_ref = ctypes.c_void_p()
        try:
            if eds.EdsCreateMemoryStream(0, ctypes.byref(stream_ref)) != eds.EDS_ERR_OK:
                return None
            if eds.EdsCreateEvfImageRef(stream_ref, ctypes.byref(evf_ref)) != eds.EDS_ERR_OK:
                return None

            err = eds.EdsDownloadEvfImage(self._camera, evf_ref)
            if err == eds.EDS_ERR_OBJECT_NOTREADY:
                return None
            if err != eds.EDS_ERR_OK:
                logger.debug(f"EdsDownloadEvfImage: 0x{err:08X}")
                return None

            ptr = ctypes.c_void_p()
            length = ctypes.c_uint64()
            eds.EdsGetPointer(stream_ref, ctypes.byref(ptr))
            eds.EdsGetLength(stream_ref, ctypes.byref(length))

            if not ptr.value or not length.value:
                return None

            return bytes(ctypes.string_at(ptr.value, int(length.value)))
        finally:
            if evf_ref.value:
                eds.EdsRelease(evf_ref)
            if stream_ref.value:
                eds.EdsRelease(stream_ref)

    # --------------------------------------------------------- capture helpers

    def _do_capture(self) -> Path:
        self._transfer_event.clear()
        self._transfer_diritem = ctypes.c_void_p(None)

        if self._evf_active:
            self._evf_stop()
            delay = self._config.capture_delay_ms / 1000.0
            logger.debug(f"waiting {delay:.2f}s after EVF stop before capture")
            time.sleep(delay)

        shutter_param = (
            eds.kEdsCameraCommand_ShutterButton_Completely_NonAF
            if self._config.no_af_capture
            else eds.kEdsCameraCommand_ShutterButton_Completely
        )
        err = eds.EdsSendCommand(self._camera, eds.kEdsCameraCommand_PressShutterButton, shutter_param)
        if err != eds.EDS_ERR_OK:
            raise RuntimeError(f"PressShutterButton failed: 0x{err:08X}")
        logger.info("capture command sent, waiting for DirItemRequestTransfer event")

        deadline = time.monotonic() + self._config.capture_timeout_s
        while not self._transfer_event.is_set():
            eds.EdsGetEvent()
            if self._camera_shutdown.is_set():
                raise RuntimeError("camera disconnected during capture")
            if time.monotonic() > deadline:
                eds.EdsSendCommand(
                    self._camera, eds.kEdsCameraCommand_PressShutterButton,
                    eds.kEdsCameraCommand_ShutterButton_OFF,
                )
                raise TimeoutError(f"no transfer event within {self._config.capture_timeout_s}s")
            time.sleep(0.05)

        eds.EdsSendCommand(
            self._camera, eds.kEdsCameraCommand_PressShutterButton,
            eds.kEdsCameraCommand_ShutterButton_OFF,
        )

        diritem = self._transfer_diritem
        if not diritem.value:
            raise RuntimeError("transfer event fired but diritem ref is null")

        try:
            return self._download_diritem(diritem)
        finally:
            eds.EdsRelease(diritem)

    def _download_diritem(self, diritem: ctypes.c_void_p) -> Path:
        info = eds.EdsDirectoryItemInfo()
        err = eds.EdsGetDirectoryItemInfo(diritem, ctypes.byref(info))
        if err != eds.EDS_ERR_OK:
            raise RuntimeError(f"EdsGetDirectoryItemInfo: 0x{err:08X}")

        filename = info.szFileName.decode("ascii", errors="replace")
        logger.info(f"downloading '{filename}' ({info.size} bytes) via USB")

        tmp_dir = Path(tempfile.gettempdir()) / "photobooth_eds"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        out_path = tmp_dir / f"capture_{int(time.time()*1000)}_{filename}"

        stream_ref = ctypes.c_void_p()
        try:
            err = eds.EdsCreateFileStreamEx(
                str(out_path),
                eds.kEdsFileCreateDisposition_CreateAlways,
                eds.kEdsAccess_ReadWrite,
                ctypes.byref(stream_ref),
            )
            if err != eds.EDS_ERR_OK:
                raise RuntimeError(f"EdsCreateFileStreamEx: 0x{err:08X}")

            err = eds.EdsDownload(diritem, info.size, stream_ref)
            if err != eds.EDS_ERR_OK:
                raise RuntimeError(f"EdsDownload: 0x{err:08X}")

            err = eds.EdsDownloadComplete(diritem)
            if err != eds.EDS_ERR_OK:
                logger.warning(f"EdsDownloadComplete: 0x{err:08X}")
        finally:
            if stream_ref.value:
                eds.EdsRelease(stream_ref)

        if not out_path.exists() or out_path.stat().st_size < 1024:
            raise RuntimeError(f"downloaded file too small or missing: {out_path}")

        logger.info(f"captured image saved: {out_path}")
        return out_path

    # --------------------------------------------------- ResilientService hooks

    def _close_digicamcontrol(self):
        """Kill digiCamControl if running — it holds the camera via PTP and blocks EDSDK."""
        if not self._config.close_digicamcontrol or sys.platform != "win32":
            return
        tl = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq CameraControl.exe"],
            capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if "cameracontrol.exe" not in tl.stdout.lower():
            return
        logger.info("digiCamControl is running and would block EDSDK — closing it")
        subprocess.run(
            ["taskkill", "/IM", "CameraControl.exe", "/F"],
            capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW,
        )
        time.sleep(2)  # give Windows a moment to release the PTP handle

    def setup_resource(self):
        self._evf_active = False
        self._camera_shutdown.clear()
        self._transfer_event.clear()

        self._close_digicamcontrol()

        err = eds.EdsInitializeSDK()
        if err != eds.EDS_ERR_OK:
            raise RuntimeError(f"EdsInitializeSDK: 0x{err:08X}")
        logger.info("EDSDK initialized")

        camera_list = ctypes.c_void_p()
        err = eds.EdsGetCameraList(ctypes.byref(camera_list))
        if err != eds.EDS_ERR_OK:
            eds.EdsTerminateSDK()
            raise RuntimeError(f"EdsGetCameraList: 0x{err:08X}")

        count = ctypes.c_uint32(0)
        eds.EdsGetChildCount(camera_list, ctypes.byref(count))
        logger.info(f"Found {count.value} Canon camera(s) via EDSDK")

        if count.value == 0:
            eds.EdsRelease(camera_list)
            eds.EdsTerminateSDK()
            raise RuntimeError("No Canon cameras found. Check USB cable, power, and that camera is in PC Connect mode.")

        idx = min(self._config.camera_index, count.value - 1)
        if idx != self._config.camera_index:
            logger.warning(f"camera_index={self._config.camera_index} exceeds count; using index {idx}")

        camera = ctypes.c_void_p()
        err = eds.EdsGetChildAtIndex(camera_list, idx, ctypes.byref(camera))
        eds.EdsRelease(camera_list)

        if err != eds.EDS_ERR_OK or not camera.value:
            eds.EdsTerminateSDK()
            raise RuntimeError(f"EdsGetChildAtIndex({idx}): 0x{err:08X}")

        self._camera = camera

        dev_info = eds.EdsDeviceInfo()
        eds.EdsGetDeviceInfo(self._camera, ctypes.byref(dev_info))
        name = dev_info.szDeviceDescription.decode("ascii", errors="replace")
        logger.info(f"Opening EDSDK session with: {name}")

        err = eds.EdsOpenSession(self._camera)
        if err != eds.EDS_ERR_OK:
            eds.EdsRelease(self._camera)
            self._camera = ctypes.c_void_p(None)
            eds.EdsTerminateSDK()
            raise RuntimeError(
                f"EdsOpenSession failed: 0x{err:08X}. "
                "Camera may already be in use by another app (EOS Utility, DigiCamControl, etc.)."
            )

        # Direct photos to PC
        saveto = ctypes.c_uint32(eds.kEdsSaveTo_Host)
        eds.EdsSetPropertyData(
            self._camera, eds.kEdsPropID_SaveTo, 0,
            ctypes.sizeof(saveto), ctypes.byref(saveto),
        )

        # Tell camera PC has plenty of free space (required when SaveTo=Host)
        cap = eds.EdsCapacity()
        cap.numberOfFreeClusters = 0x7FFFFFFF
        cap.bytesPerSector = 512
        cap.reset = 1
        eds.EdsSetCapacity(self._camera, cap)

        # Register event handlers
        eds.EdsSetObjectEventHandler(self._camera, eds.kEdsObjectEvent_All, self._obj_handler, None)
        eds.EdsSetCameraStateEventHandler(self._camera, eds.kEdsStateEvent_All, self._state_handler, None)

        logger.info(f"Canon EDSDK ready: {name} (camera_index={idx})")

    def teardown_resource(self):
        if self._evf_active:
            try:
                self._evf_stop()
            except Exception:
                pass

        if self._camera.value:
            try:
                eds.EdsCloseSession(self._camera)
                logger.debug("EdsCloseSession OK")
            except Exception as e:
                logger.warning(f"EdsCloseSession error: {e}")
            eds.EdsRelease(self._camera)
            self._camera = ctypes.c_void_p(None)

        try:
            eds.EdsTerminateSDK()
            logger.debug("EdsTerminateSDK OK")
        except Exception as e:
            logger.warning(f"EdsTerminateSDK error: {e}")

        logger.info("Canon EDSDK session closed")

    def run_service(self):
        self._on_configure_optimized_for_idle()
        preview_failcount = 0

        while not self._stop_event.is_set():
            # Dispatch pending SDK events — this is how callbacks (object/state) fire
            eds.EdsGetEvent()

            if self._camera_shutdown.is_set():
                logger.error("Camera disconnected (Shutdown event) — service will restart")
                break

            # ---- capture path ----
            if self._hires_data.request.is_set():
                logger.debug("hires capture requested")
                try:
                    filepath = self._do_capture()
                    with self._hires_data.condition:
                        self._hires_data.filepath = filepath
                        self._hires_data.condition.notify_all()
                except Exception as exc:
                    logger.error(f"capture failed: {exc}")
                    with self._hires_data.condition:
                        self._hires_data.filepath = None
                        self._hires_data.condition.notify_all()
                finally:
                    self._hires_data.request.clear()
                    # Mark EVF as stopped — will restart on next liveview request
                    self._evf_active = False
                continue

            # ---- liveview path ----
            if self.livestream_requested:
                if not self._evf_active:
                    self._evf_start()
                    time.sleep(0.3)  # camera needs a moment to start EVF output

                if self._evf_active:
                    frame = self._download_evf_frame()
                    if frame:
                        preview_failcount = 0
                        with self._lores_data.condition:
                            self._lores_data.data = frame
                            self._lores_data.condition.notify_all()
                        self._frame_tick()
                    else:
                        preview_failcount += 1
                        if preview_failcount > 30:
                            logger.error("EVF frames missing for too long — service will restart")
                            break
                        time.sleep(0.1)
                        continue
            else:
                if self._evf_active:
                    self._evf_stop()

            time.sleep(0.08)  # ~12 fps EVF poll ceiling

        logger.info("CanonedsBackend run_service exits")
