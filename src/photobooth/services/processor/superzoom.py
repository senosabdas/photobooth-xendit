import logging
from pathlib import Path
from uuid import uuid4

from ... import PATH_PROCESSED, PATH_UNPROCESSED
from ...database.models import Mediaitem, MediaitemTypes
from ...utils.helper import filename_str_time
from ..config.groups.actions import SingleImageProcessing
from ..mediaprocessing.processes import process_and_generate_superzoom
from .base import Capture, CaptureSet, JobModelBase
from .collage import JobModelCollage

logger = logging.getLogger(__name__)


class JobModelSuperzoom(JobModelCollage):
    """Captures wide + tele simultaneously in one countdown, generates superzoom MP4."""

    _media_type = MediaitemTypes.animation

    @property
    def total_captures_to_take(self) -> int:
        # Single counting→capture cycle; both cameras fire in parallel inside on_enter_capture.
        return 1

    def _capture_slot_indices(self) -> list[int]:
        # Expose only slot 0 so the countdown live view switches to the wide camera.
        return [0]

    def on_enter_capture(self):
        """Trigger wide and tele cameras at the same time, one CaptureSet per slot."""
        slots = self._configuration_set.processing.camera_slot_per_capture or [0, 1]
        logger.info(f"superzoom: simultaneous capture from slots {slots}")

        self._acquisition_service.signalbackend_configure_optimized_for_hq_capture()

        filepaths = self._acquisition_service.wait_for_still_files_simultaneous(slots)

        for fp in filepaths:
            self._capture_sets.append(CaptureSet([Capture(fp)]))

    def on_enter_completed(self):
        # Restore default live backend — all captures done.
        self._acquisition_service.set_active_live_backend(None)
        # Call grandparent directly to skip JobModelCollage's collage phase 2.
        JobModelBase.on_enter_completed(self)

        captures = [cs.captures[0] for cs in self._capture_sets]

        # Phase 1: basic processing of each capture (no per-slot filters)
        phase1_mediaitems: list[Mediaitem] = []
        for capture in captures:
            mi = self.complete_phase1image(
                capture.filepath,
                self._configuration_set.jobcontrol.show_individual_captures_in_gallery,
                SingleImageProcessing(),
            )
            phase1_mediaitems.append(mi)

        # Phase 2: generate superzoom MP4
        fname = Path(filename_str_time()).with_suffix(".mp4")
        phase2_mediaitem = Mediaitem(
            id=uuid4(),
            job_identifier=self._job_identifier,
            media_type=self._media_type,
            session_token=self._session_token,
            unprocessed=Path(PATH_UNPROCESSED, fname),
            processed=Path(PATH_PROCESSED, fname),
            pipeline_config=self._configuration_set.processing.model_dump(mode="json"),
        )

        process_and_generate_superzoom([m.processed for m in phase1_mediaitems], phase2_mediaitem)

        assert phase2_mediaitem.unprocessed.is_file()
        assert phase2_mediaitem.processed.is_file()

        self._phase1_mediaitems = phase1_mediaitems
        self.set_results([*phase1_mediaitems, phase2_mediaitem], phase2_mediaitem.id)
