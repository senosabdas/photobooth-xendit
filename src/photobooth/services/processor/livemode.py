import logging
from pathlib import Path
from uuid import uuid4

from statemachine import Event

from ... import PATH_CAMERA_ORIGINAL, PATH_PROCESSED, PATH_UNPROCESSED
from ...database.models import Mediaitem, MediaitemTypes
from ...utils.helper import filename_str_time
from ..acquisition import AcquisitionService
from ..config.groups.actions import LiveModeConfigurationSet
from ..mediaprocessing.processes import process_livemode_video
from ..mediaprocessing.steps.video import LiveModeLayoutInfo
from .base import Capture, CaptureSet, JobModelBase

logger = logging.getLogger(__name__)


class JobModelLiveMode(JobModelBase[LiveModeConfigurationSet]):
    """
    Live Mode Video: recording starts immediately when countdown begins and stops when countdown ends.
    The resulting MP4 is composited into the triggering action's print layout (slots + frame).
    """

    _media_type = MediaitemTypes.video

    def __init__(
        self,
        configuration_set: LiveModeConfigurationSet,
        acquisition_service: AcquisitionService,
        layout_info: LiveModeLayoutInfo | None = None,
    ):
        super().__init__(configuration_set, acquisition_service=acquisition_service)
        self._video_file: Path | None = None
        self._layout_info = layout_info

    @property
    def total_captures_to_take(self) -> int:
        return 1

    def on_enter_counting(self):
        import time as _time

        _t_enter = _time.monotonic()
        self._acquisition_service.thrill_video()
        self._acquisition_service.signalbackend_configure_optimized_for_video()

        _t_pre_record = _time.monotonic()
        self._video_file = self._acquisition_service.start_recording(
            video_framerate=self._configuration_set.processing.video_framerate
        )
        _t_post_record = _time.monotonic()
        logger.info(
            f"live mode: recording started to {self._video_file} "
            f"(thrill+signal={_t_pre_record - _t_enter:.2f}s, start_recording_blocked={_t_post_record - _t_pre_record:.2f}s)"
        )

        # Skip the shutter offset — that compensates HQ-still capture lag, irrelevant for
        # lores video which records continuously. Recording window must equal countdown.
        self._t_countdown_start = _time.monotonic()
        self.start_countdown(0.0)

    def on_exit_counting(self):
        import time as _time

        super().on_exit_counting()  # wait_countdown_finished() — blocks until countdown done
        _t_countdown_end = _time.monotonic()
        _countdown_elapsed = _t_countdown_end - getattr(self, "_t_countdown_start", _t_countdown_end)
        # Stop recording exactly when countdown ends
        self._acquisition_service.stop_recording()
        _t_after_stop = _time.monotonic()
        logger.info(
            f"live mode: recording stopped at countdown end "
            f"(countdown_elapsed={_countdown_elapsed:.2f}s, stop_blocked={_t_after_stop - _t_countdown_end:.2f}s, "
            f"file={self._video_file})"
        )

    def on_enter_capture(self):
        assert self._video_file is not None, "video file not set — recording was not started"
        captureset = CaptureSet([Capture(self._video_file)])
        self._capture_sets.append(captureset)
        logger.info("live mode: capture registered (recording already complete)")

    def on_exit_capture(self):
        pass  # recording already stopped at countdown end

    def on_enter_approval(self): ...

    def on_exit_approval(self, event: Event): ...

    def on_enter_completed(self):
        super().on_enter_completed()

        capture_to_process = self._capture_sets[0].captures[0].filepath
        logger.debug(f"live mode: processing recorded video {capture_to_process=}")

        original_filenamepath = Path(filename_str_time()).with_suffix(".mp4")

        # move to originals first so the file is safe even if processing fails
        captured_original = capture_to_process.rename(Path(PATH_CAMERA_ORIGINAL, original_filenamepath))

        mediaitem = Mediaitem(
            id=uuid4(),
            job_identifier=self._job_identifier,
            media_type=self._media_type,
            unprocessed=Path(PATH_UNPROCESSED, original_filenamepath),
            processed=Path(PATH_PROCESSED, original_filenamepath),
            captured_original=captured_original,
            pipeline_config=self._configuration_set.processing.model_dump(mode="json"),
            session_token=self._session_token,
        )

        process_livemode_video(captured_original, mediaitem, layout_info=self._layout_info)

        assert mediaitem.unprocessed.is_file()
        assert mediaitem.processed.is_file()
        assert mediaitem.captured_original and mediaitem.captured_original.is_file()

        self.set_results(mediaitem, mediaitem.id)

        logger.info(f"live mode: completed {mediaitem=}")

    def on_exit_completed(self): ...

    def on_enter_finished(self): ...
