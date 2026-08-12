import logging
import subprocess
import sys
import tempfile
import time
import urllib.parse
from pathlib import Path
from threading import Condition

import requests

from ..config.groups.cameras import GroupCameraDigicamcontrol
from .abstractbackend import AbstractBackend, GeneralBytesResult

logger = logging.getLogger(__name__)


class DigicamcontrolBackend(AbstractBackend):
    r"""
    Digicamcontrol backend implementation

    Quirks:
        - using webfrontend only possible via IPv4! Sending requests first to localhost(IPV6) results in timeout,
          retry and a delay of 2 seconds on every request

    How to use Livestream
        - URL: http://localhost:5513/liveview.jpg
        - URL to simple digicamcontrol remoteapp: localhost:5513
        - start liveview:
        - http://localhost:5513/?CMD=LiveViewWnd_Show
        - http://localhost:5513/?CMD=All_Minimize  (issue at least one time to hide live preview, window should not popup on further liveview-starts)
        - stop liveview:
        - http://localhost:5513/?CMD=LiveViewWnd_Hide
        - capture from liveview (bad quality):
        - http://localhost:5513/?CMD=LiveView_Capture

    Capture photo

    via webinterface:
        - capture regular photo:
        http://localhost:5513/?slc=set&param1=session.folder&param2=c:\pictures
        http://localhost:5513/?slc=set&param1=session.filenametemplate&param2=capture1
        http://localhost:5513/?slc=capture&param1=&param2=
        - get session data for debugging:
        - http://localhost:5513/session.json
        - download photos:
        - specific file: http://localhost:5513/image/DSC_0001.jpg
        - last pic taken: http://localhost:5513/?slc=get&param1=lastcaptured&param2= ("returns a character if capture in progress")

    via remotecmd
        - capture regular photo:
        CameraControlRemoteCmd.exe /c capture c:\pictures\capture1.jpg

    """

    def __init__(self, config: GroupCameraDigicamcontrol):
        self._config: GroupCameraDigicamcontrol = config
        super().__init__(orientation=config.orientation)

        self._enabled_liveview: bool = False
        self._lores_data: GeneralBytesResult = GeneralBytesResult(data=b"", condition=Condition())

    def _url(self, path: str) -> str:
        """Build a digiCamControl URL. When camera_serial is configured, cameraserial
        query parameter is appended so the command targets that specific DSLR in a
        multi-camera setup. Endpoints without a `?` (/session.json, /liveview.jpg,
        /image/...) are returned unchanged — those are global to the digiCamControl
        instance, not per-camera."""
        url = f"{self._config.base_url}{path}"
        if self._config.camera_serial and "?" in url:
            url = f"{url}&cameraserial={urllib.parse.quote(self._config.camera_serial, safe='')}"
        return url

    def start(self):
        super().start()

    def stop(self):
        super().stop()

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

            # Wait a bit longer than the worker's polling timeout so the worker reports
            # the precise reason (capture vs transfer) instead of this generic message.
            wait_timeout = self._config.capture_timeout_s + 10
            if not self._hires_data.condition.wait(timeout=wait_timeout):
                self._hires_data.request.clear()
                raise TimeoutError(
                    f"timeout receiving frames ({wait_timeout}s) — check digiCamControl is running, "
                    "camera connected, and not in Movie mode"
                )

            if not self._hires_data.filepath:
                raise RuntimeError("capture completed but no file path was set — check previous logs for capture errors")
            return self._hires_data.filepath

    #
    # INTERNAL FUNCTIONS
    #

    def _wait_for_lores_image(self, index_subdevice: int = 0) -> bytes:
        if index_subdevice > 0:
            raise RuntimeError("streaming from subdevices > 0 is not supported on this backend.")

        self.pause_wait_for_lores_while_hires_capture()
        with self._lores_data.condition:
            if not self._lores_data.condition.wait(timeout=0.5):
                raise TimeoutError("timeout receiving frames")

            return self._lores_data.data

    def _on_configure_optimized_for_hq_capture(self): ...

    def _on_configure_optimized_for_hq_preview(self): ...

    def _on_configure_optimized_for_idle(self): ...

    def _on_configure_optimized_for_livestream_paused(self): ...

    def _enable_liveview(self):
        logger.debug("enable liveview and minimize windows")
        try:
            session = requests.Session()
            r = session.get(self._url("/?CMD=LiveViewWnd_Show"))
            r.raise_for_status()
            r = session.get(self._url("/?CMD=All_Minimize"))
            r.raise_for_status()
            # Hide AF "active area" rectangle overlay drawn on liveview.jpg.
            # digiCamControl resets this toggle to ON on every start, so we re-issue it here.
            try:
                session.get(self._url("/?CMD=LiveView_NoProcess"), timeout=2)
            except requests.RequestException as exc:
                logger.debug(f"could not send LiveView_NoProcess: {exc}")
            # Enforce transfer mode now that we know dCC is reachable.
            try:
                transfer_param = urllib.parse.quote(self._config.transfer_mode, safe="")
                r = session.get(self._url(f"/?slc=set&param1=transfer&param2={transfer_param}"), timeout=5)
                logger.info(f"transfer mode enforced to '{self._config.transfer_mode}': {r.text.strip()!r}")
            except Exception as exc:
                logger.warning(f"could not enforce transfer mode: {exc}")
        except Exception as exc:
            logger.exception(exc)
            logger.error("fail set preview mode! no power? no connection?")
        else:
            logger.debug("set preview mode successful")

        self._enabled_liveview = True

    def _ensure_dcc_running(self):
        """Launch CameraControl.exe if the digiCamControl web server is not reachable.

        Only acts when auto_launch_app is enabled, the platform is Windows, and
        base_url points at this machine — a remote digiCamControl cannot be launched
        from here. Waits until the web server responds (max ~30s) so run_service
        does not immediately fail its first requests.
        """
        if not self._config.auto_launch_app or not self._config.app_exe_path or sys.platform != "win32":
            return

        host = urllib.parse.urlparse(self._config.base_url).hostname
        if host not in ("127.0.0.1", "localhost", "::1"):
            return

        try:
            requests.get(f"{self._config.base_url}/session.json", timeout=2)
            return  # already up
        except requests.RequestException:
            pass

        exe = Path(self._config.app_exe_path)
        if not exe.exists():
            logger.warning(f"digiCamControl auto-launch skipped: {exe} not found")
            return

        # If the process exists but the web server is not up yet, it is probably
        # still starting — skip launching a second instance and just wait below.
        tl = subprocess.run(
            ["tasklist", "/FI", f"IMAGENAME eq {exe.name}"],
            capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if exe.name.lower() not in tl.stdout.lower():
            logger.info(f"launching digiCamControl: {exe}")
            # 'start /min' via cmd — same as the old start.bat; STARTF_USESHOWWINDOW
            # is not reliably honored by WinForms apps.
            subprocess.Popen(
                f'start "" /min "{exe}"',
                shell=True, creationflags=subprocess.CREATE_NO_WINDOW,
            )

        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            try:
                requests.get(f"{self._config.base_url}/session.json", timeout=2)
                logger.info("digiCamControl web server is up")
                return
            except requests.RequestException:
                time.sleep(1)
        logger.warning("digiCamControl did not become reachable within 30s — backend will keep retrying")

    def setup_resource(self):
        self._enabled_liveview: bool = False
        self._ensure_dcc_running()

    def teardown_resource(self):
        # when stopping the backend also stop the livestream by following command.
        # if livestream is stopped, the camera is available to other processes again.
        session = requests.Session()
        session.get(self._url("/?CMD=LiveViewWnd_Hide"))
        # not raise_for_status, because we ignore and want to continue stopping the backend

    def run_service(self):
        # start in preview mode
        self._on_configure_optimized_for_idle()

        session = requests.Session()

        # Try to enforce transfer mode immediately. If dCC isn't running yet this will fail silently —
        # _enable_liveview() will enforce it again once the connection is confirmed working.
        try:
            transfer_param = urllib.parse.quote(self._config.transfer_mode, safe="")
            r = session.get(self._url(f"/?slc=set&param1=transfer&param2={transfer_param}"), timeout=5)
            logger.info(f"transfer mode enforced to '{self._config.transfer_mode}': {r.text.strip()!r}")
        except Exception as exc:
            logger.debug(f"transfer mode not set at startup (dCC not running yet?): {exc}")

        preview_failcounter = 0

        while not self._stop_event.is_set():  # repeat until stopped
            if self._hires_data.request.is_set():
                logger.debug("triggered capture")

                try:
                    # Stop live view before capture — Canon M50 returns 0x8D0C (LV_REL_PROHIBIT) if liveview is active
                    if self._enabled_liveview:
                        try:
                            session.get(self._url("/?CMD=LiveViewWnd_Hide"), timeout=3)
                            delay = self._config.capture_delay_ms / 1000.0
                            logger.debug(f"waiting {delay}s after liveview stop before capture")
                            time.sleep(delay)
                        except Exception as exc:
                            logger.warning(f"could not stop liveview before capture: {exc}")

                    # Use CameraControlRemoteCmd.exe for direct-to-file capture — bypasses
                    # digiCamControl transfer/session settings entirely.
                    tmp_dir = Path(tempfile.gettempdir()) / "photobooth_dcc"
                    tmp_dir.mkdir(parents=True, exist_ok=True)
                    out_file = tmp_dir / f"capture_{int(time.time()*1000)}.jpg"

                    # Strategy: track new files via /session.json (digiCamControl's authoritative file list).
                    # `lastcaptured` API returns "?" for save-to-card mode, but session.json always tracks
                    # downloaded files with their absolute local paths.

                    # Snapshot existing files in session before capture
                    files_before_ids = set()
                    capture_start_time = time.time()
                    try:
                        r = session.get(f"{self._config.base_url}/session.json", timeout=5)
                        r.raise_for_status()
                        sdata = r.json()
                        existing_files = sdata.get("Files", [])
                        files_before_ids = {f.get("Id") for f in existing_files}
                        logger.info(
                            f"session has {len(files_before_ids)} files before capture. "
                            f"Folder={sdata.get('Folder')!r} "
                            f"DownloadThumbOnly={sdata.get('DownloadThumbOnly')} "
                            f"DownloadOnlyJpg={sdata.get('DownloadOnlyJpg')}"
                        )
                    except Exception as exc:
                        logger.warning(f"could not read session.json snapshot: {exc}")

                    # Trigger capture via web API.
                    # Use capture_timeout_s as the request timeout — some cameras/transfer
                    # modes cause digiCamControl to hold the HTTP response until transfer
                    # starts, which can exceed the old hardcoded 10 s limit.
                    cmd_name = "capturenoaf" if self._config.no_af_capture else "capture"
                    logger.info(f"triggering capture via web API ({cmd_name})")
                    r = session.get(self._url(f"/?slc={cmd_name}&param1=&param2="), timeout=self._config.capture_timeout_s)
                    r.raise_for_status()
                    capture_response = r.text.strip()
                    logger.info(f"capture response: {capture_response!r}")
                    if capture_response.lower() not in ("ok", ""):
                        if "error" in capture_response.lower() or "message:" in capture_response.lower():
                            import re
                            m = re.search(r"message:\s*(.+?)(?:\r|\n|;|$)", capture_response, re.IGNORECASE)
                            cam_msg = m.group(1).strip() if m else capture_response
                            raise RuntimeError(
                                f"Camera error: {cam_msg}. Cek: card terpasang? mode P/Av/Tv/M? lens cap dilepas?"
                            )

                    # Poll session.json for new file entry
                    captured_filepath = None
                    last_logged_count = len(files_before_ids)
                    poll_interval = 0.4
                    max_attempts = max(1, int(self._config.capture_timeout_s / poll_interval))
                    for attempt in range(max_attempts):
                        time.sleep(poll_interval)
                        try:
                            r = session.get(f"{self._config.base_url}/session.json", timeout=5)
                            r.raise_for_status()
                            sdata = r.json()
                            all_files = sdata.get("Files", [])
                            if len(all_files) != last_logged_count and attempt % 3 == 0:
                                logger.info(f"poll {attempt}: session has {len(all_files)} files (was {last_logged_count})")
                                last_logged_count = len(all_files)

                            new_files = [f for f in all_files if f.get("Id") not in files_before_ids]
                            if new_files:
                                newest = max(new_files, key=lambda f: f.get("FileDate", ""))
                                file_path = newest.get("FileName", "")
                                logger.info(
                                    f"NEW file in session: name={newest.get('Name')!r} "
                                    f"path={file_path!r} date={newest.get('FileDate')!r} "
                                    f"isJpg={newest.get('IsJpg')} isRaw={newest.get('IsRaw')}"
                                )
                                if file_path and Path(file_path).exists():
                                    size = Path(file_path).stat().st_size
                                    if size >= 1024:
                                        captured_filepath = Path(file_path)
                                        logger.info(f"using local file: {file_path} ({size} bytes)")
                                        break
                                    else:
                                        logger.warning(f"file too small ({size} bytes), may still be downloading")
                                        continue
                                # File listed but not on disk — try /image/<basename> fallback
                                basename = newest.get("Name") or Path(file_path).name
                                if basename:
                                    out_file = tmp_dir / f"capture_{int(time.time()*1000)}_{basename}"
                                    try:
                                        r = session.get(
                                            f"{self._config.base_url}/image/{urllib.parse.quote(basename, safe='')}",
                                            timeout=20,
                                        )
                                        if r.status_code == 200 and r.content and len(r.content) >= 1024:
                                            out_file.write_bytes(r.content)
                                            captured_filepath = out_file
                                            logger.info(f"downloaded via /image/: {len(r.content)} bytes")
                                            break
                                        else:
                                            logger.debug(f"/image/ returned status={r.status_code} size={len(r.content)}")
                                    except requests.RequestException as exc:
                                        logger.debug(f"/image/ download not ready yet: {exc}")
                        except Exception as exc:
                            logger.debug(f"session.json poll error: {exc}")

                    if not captured_filepath:
                        # Final diagnostic — fetch session.json one more time to log state
                        try:
                            r = session.get(f"{self._config.base_url}/session.json", timeout=5)
                            sdata = r.json()
                            all_files = sdata.get("Files", [])
                            logger.error(
                                f"GIVING UP after {time.time()-capture_start_time:.1f}s. "
                                f"session has {len(all_files)} files total (before capture: {len(files_before_ids)}). "
                                f"Latest 3 files: {[(f.get('Name'), f.get('FileDate')) for f in all_files[-3:]]}"
                            )
                        except Exception:
                            pass
                        raise RuntimeError(
                            "Capture OK but no new file appeared in session.json. "
                            "Cek log INFO untuk lihat state session.json. "
                            "Kemungkinan: (1) kamera triggered tapi gagal save ke PC, "
                            "(2) save mode = camera only (digiCamControl tidak track), "
                            "(3) DownloadThumbOnly masih ON."
                        )

                    # success
                    with self._hires_data.condition:
                        self._hires_data.filepath = captured_filepath
                        self._hires_data.condition.notify_all()

                except Exception as exc:
                    logger.critical(f"error capture! check logs for errors. {exc}")
                    # notify the waiter immediately so it doesn't wait 30s timeout
                    with self._hires_data.condition:
                        self._hires_data.filepath = None
                        self._hires_data.condition.notify_all()

                finally:
                    # only capture one pic and return to lores streaming afterwards
                    self._hires_data.request.clear()
                    # restart live view after capture
                    self._enabled_liveview = False

            else:
                # one time enable liveview
                if self.livestream_requested and not self._enabled_liveview:
                    self._enable_liveview()

                if self._enabled_liveview:
                    try:
                        # r = session.get("http://127.0.0.1:5514/live") #different port also!
                        r = session.get(f"{self._config.base_url}/liveview.jpg")
                        r.raise_for_status()

                        if self._lores_data.data and (self._lores_data.data == r.content):
                            raise RuntimeError(
                                "received same frame again - digicamcontrol liveview might be closed or delivers "
                                "low framerate only. Consider to reduce resolution or Livepreview Framerate."
                            )

                    except Exception as exc:
                        preview_failcounter += 1

                        if preview_failcounter <= 10:
                            logger.warning(f"error capturing frame from DSLR: {exc}")
                            # abort this loop iteration and continue sleeping...
                            time.sleep(0.5)  # add another delay to avoid flooding logs

                            continue  # continue and try in next run to get one...
                        else:
                            logger.critical(f"aborting capturing frame, camera disconnected? {exc}")
                            # stop device requested by leaving worker loop, so supvervisor can restart
                            break  # finally failed: exit worker fun, because no camera avail. connect fun supervises and reconnects
                    else:
                        preview_failcounter = 0

                    if not r.content:
                        # Empty frame — camera/liveview not ready yet. Skip without crashing the service.
                        logger.debug("liveview.jpg returned empty content, skipping frame")
                        time.sleep(0.2)
                        continue

                    with self._lores_data.condition:
                        self._lores_data.data = r.content
                        self._lores_data.condition.notify_all()

                    self._frame_tick()

                    # limit fps to a reasonable amount. otherwise getting liveview.jpg would lead to 100% cpu as it's getting images way too often.
                    time.sleep(0.1)

            # wait for trigger...
            time.sleep(0.05)

        logger.warning("_worker_fun exits")
