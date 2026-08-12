"""
Canon Camera Control API (CCAPI) backend.

Connects directly to a Canon camera over WiFi using Canon's built-in REST API,
without needing digiCamControl. CCAPI must be enabled on the camera first using
the Canon CCAPI Activation Tool.

Supported cameras: EOS R series, EOS M50 II, select PowerShot models.

Connection flow:
  1. Enable CCAPI on camera (one-time, via Activation Tool)
  2. Connect camera to same WiFi as this PC (or use camera's AP mode)
  3. Set camera_ip to the camera's IP address
  4. Camera serves REST API at http://<camera-ip>:8080/ccapi

Liveview: GET /ccapi/ver100/shooting/liveview/flip — returns one JPEG per request (flip mode)
Capture: POST /ccapi/ver100/shooting/control/shutterbutton → poll event/polling for new file → download
"""

import json
import logging
import tempfile
import time
from pathlib import Path
from threading import Condition

import requests

from ..config.groups.cameras import GroupCameraCanonccapi
from .abstractbackend import AbstractBackend, GeneralBytesResult

logger = logging.getLogger(__name__)


class CanonccapiBackend(AbstractBackend):
    def __init__(self, config: GroupCameraCanonccapi):
        self._config: GroupCameraCanonccapi = config
        super().__init__(orientation=config.orientation)

        self._enabled_liveview: bool = False
        self._lores_data: GeneralBytesResult = GeneralBytesResult(data=b"", condition=Condition())
        self._session: requests.Session = requests.Session()

    # ------------------------------------------------------------------
    # URL helpers
    # ------------------------------------------------------------------

    def _base_url(self) -> str:
        return f"http://{self._config.camera_ip}:{self._config.camera_port}/ccapi"

    def _api_url(self, path: str) -> str:
        return f"{self._base_url()}/{self._config.api_version}/{path}"

    # ------------------------------------------------------------------
    # AbstractBackend lifecycle
    # ------------------------------------------------------------------

    def start(self):
        super().start()

    def stop(self):
        super().stop()

    def setup_resource(self):
        self._enabled_liveview = False
        self._session = requests.Session()
        self._session.headers.update({"Content-Type": "application/json"})
        self._verify_camera_reachable()

    def teardown_resource(self):
        if self._enabled_liveview:
            self._disable_liveview()

    def run_service(self):
        while not self._stop_event.is_set():
            if self._hires_data.request.is_set():
                self._do_capture()
            else:
                if self.livestream_requested and not self._enabled_liveview:
                    self._enable_liveview()

                if self._enabled_liveview:
                    self._grab_liveview_frame()
                else:
                    time.sleep(0.05)

    # ------------------------------------------------------------------
    # Liveview / lores
    # ------------------------------------------------------------------

    def _wait_for_lores_image(self, index_subdevice: int = 0) -> bytes:
        if index_subdevice > 0:
            raise RuntimeError("streaming from subdevices > 0 is not supported on this backend.")

        self.pause_wait_for_lores_while_hires_capture()
        with self._lores_data.condition:
            if not self._lores_data.condition.wait(timeout=0.5):
                raise TimeoutError("timeout receiving liveview frame")
            return self._lores_data.data

    def _enable_liveview(self):
        try:
            url = self._api_url("shooting/liveview")
            body = json.dumps({"liveviewsize": self._config.liveview_size, "cameradisplay": "on"})
            r = self._session.post(url, data=body, timeout=5)
            r.raise_for_status()
            self._enabled_liveview = True
            logger.info(f"CCAPI liveview started (size={self._config.liveview_size})")
        except Exception as exc:
            logger.error(f"CCAPI: could not start liveview: {exc}")

    def _disable_liveview(self):
        try:
            url = self._api_url("shooting/liveview")
            body = json.dumps({"liveviewsize": "off", "cameradisplay": "off"})
            r = self._session.post(url, data=body, timeout=5)
            r.raise_for_status()
            logger.info("CCAPI liveview stopped")
        except Exception as exc:
            logger.warning(f"CCAPI: could not stop liveview: {exc}")
        finally:
            self._enabled_liveview = False

    def _grab_liveview_frame(self):
        try:
            url = self._api_url("shooting/liveview/flip")
            r = self._session.get(url, timeout=2)
            if r.status_code == 200 and r.content:
                self._frame_tick()
                with self._lores_data.condition:
                    self._lores_data.data = r.content
                    self._lores_data.condition.notify_all()
            else:
                time.sleep(0.1)
        except Exception as exc:
            logger.warning(f"CCAPI: liveview frame error: {exc}")
            time.sleep(0.3)

    # ------------------------------------------------------------------
    # Still capture / hires
    # ------------------------------------------------------------------

    def _wait_for_still_file(self) -> Path:
        with self._hires_data.condition:
            self._hires_data.request.set()
            wait_timeout = self._config.capture_timeout_s + 10
            if not self._hires_data.condition.wait(timeout=wait_timeout):
                self._hires_data.request.clear()
                raise TimeoutError(
                    f"timeout ({wait_timeout}s) waiting for capture — "
                    "check camera: card inserted? not in video mode? CCAPI enabled?"
                )
            if not self._hires_data.filepath:
                raise RuntimeError("capture completed but no file path was set — see earlier logs")
            return self._hires_data.filepath

    def _wait_for_multicam_files(self) -> list[Path]:
        raise NotImplementedError("CCAPI backend does not support multicam capture")

    def _do_capture(self):
        try:
            # Stop liveview before capture (some Canon cameras refuse to shoot while LV is active)
            if self._enabled_liveview:
                self._disable_liveview()
                delay = self._config.capture_delay_ms / 1000.0
                if delay > 0:
                    logger.debug(f"CCAPI: waiting {delay}s after liveview stop")
                    time.sleep(delay)

            # Trigger shutter
            url = self._api_url("shooting/control/shutterbutton")
            body = json.dumps({"af": self._config.af_on_capture})
            logger.info(f"CCAPI: triggering shutter (af={self._config.af_on_capture})")
            r = self._session.post(url, data=body, timeout=15)
            r.raise_for_status()
            logger.info(f"CCAPI: shutter response status={r.status_code} body={r.text[:200]!r}")

            # Poll events until camera reports a new file
            captured = self._poll_for_new_file()
            if not captured:
                raise RuntimeError(
                    "Capture OK but no new file detected via event/polling. "
                    "Check: card inserted, capture mode set to store on card, "
                    "capture_timeout_s not too short."
                )

            with self._hires_data.condition:
                self._hires_data.filepath = captured
                self._hires_data.condition.notify_all()

        except Exception as exc:
            logger.critical(f"CCAPI: capture failed: {exc}")
            with self._hires_data.condition:
                self._hires_data.filepath = None
                self._hires_data.condition.notify_all()
        finally:
            self._hires_data.request.clear()
            self._enabled_liveview = False  # will re-enable on next liveview poll

    # ------------------------------------------------------------------
    # Event polling + file download
    # ------------------------------------------------------------------

    def _poll_for_new_file(self) -> Path | None:
        """Poll event/polling until camera reports an added file, then download it."""
        event_url = self._api_url("event/polling")
        tmp_dir = Path(tempfile.gettempdir()) / "photobooth_ccapi"
        tmp_dir.mkdir(parents=True, exist_ok=True)

        poll_interval = 0.5
        max_attempts = max(1, int(self._config.capture_timeout_s / poll_interval))

        for attempt in range(max_attempts):
            time.sleep(poll_interval)
            try:
                r = self._session.get(event_url, timeout=6)
                if r.status_code != 200:
                    continue

                data = r.json()
                added_urls = self._extract_added_contents(data)
                if added_urls:
                    logger.info(f"CCAPI: event reports {len(added_urls)} new file(s): {added_urls[0]!r}")
                    # Download the first new file (the captured image)
                    return self._download_content(added_urls[0], tmp_dir)

                if attempt % 5 == 0:
                    logger.debug(f"CCAPI: polling attempt {attempt}/{max_attempts}, no new file yet")

            except Exception as exc:
                logger.debug(f"CCAPI: event poll error (attempt {attempt}): {exc}")

        logger.error(f"CCAPI: gave up polling after {max_attempts} attempts ({self._config.capture_timeout_s}s)")
        return None

    def _extract_added_contents(self, data: dict | list) -> list[str]:
        """Parse event/polling response and return URLs of newly added files."""
        # Canon CCAPI event format: {"contentnotify": {"addedcontents": ["http://..."]}}
        # or a list of such objects
        if isinstance(data, list):
            for item in data:
                result = self._extract_added_contents(item)
                if result:
                    return result
        elif isinstance(data, dict):
            cn = data.get("contentnotify")
            if isinstance(cn, dict):
                added = cn.get("addedcontents", [])
                if added:
                    return [str(u) for u in added]
            # Some camera models wrap events differently
            for value in data.values():
                if isinstance(value, (dict, list)):
                    result = self._extract_added_contents(value)
                    if result:
                        return result
        return []

    def _download_content(self, file_url: str, tmp_dir: Path) -> Path | None:
        """Download a file from the camera by its content URL."""
        try:
            # ?kind=original gets the full-resolution original image
            url = file_url if "?kind=" in file_url else f"{file_url}?kind=original"
            logger.info(f"CCAPI: downloading {url}")
            r = self._session.get(url, timeout=30)
            r.raise_for_status()

            if len(r.content) < 1024:
                logger.warning(f"CCAPI: downloaded file is too small ({len(r.content)} bytes), skipping")
                return None

            stem = Path(file_url.split("?")[0]).name
            out_path = tmp_dir / f"ccapi_{int(time.time() * 1000)}_{stem}"
            out_path.write_bytes(r.content)
            logger.info(f"CCAPI: saved {len(r.content):,} bytes → {out_path}")
            return out_path

        except Exception as exc:
            logger.error(f"CCAPI: download failed from {file_url}: {exc}")
            return None

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _verify_camera_reachable(self):
        """Probe the camera's /ccapi endpoint and log what we find."""
        try:
            r = self._session.get(self._base_url(), timeout=5)
            r.raise_for_status()
            data = r.json()
            versions = list(data.keys())
            logger.info(f"CCAPI: camera reachable at {self._base_url()}. Supported API versions: {versions}")
        except Exception as exc:
            logger.error(
                f"CCAPI: camera not reachable at {self._base_url()}: {exc}. "
                "Check: camera WiFi connected, CCAPI enabled, correct IP/port."
            )
