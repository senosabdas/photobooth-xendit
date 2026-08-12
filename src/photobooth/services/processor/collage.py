import logging
from pathlib import Path
from uuid import uuid4

from statemachine import Event

from ... import PATH_PROCESSED, PATH_UNPROCESSED
from ...appconfig import appconfig
from ...database.models import Mediaitem, MediaitemTypes
from ...utils.helper import filename_str_time
from ..acquisition import AcquisitionService
from PIL import Image as PILImage

from ..config.groups.actions import AnimationProcessing, CollageConfigurationSet, SingleImageProcessing
from ..config.models.models import AnimationMergeDefinition, PluginFilters
from ..mediaprocessing.processes import process_and_generate_animation, process_and_generate_animation_as_mp4, process_and_generate_collage
from .base import Capture, CaptureSet, JobModelBase

logger = logging.getLogger(__name__)


class JobModelCollage(JobModelBase[CollageConfigurationSet]):
    _media_type = MediaitemTypes.collage

    def __init__(self, configuration_set: CollageConfigurationSet, acquisition_service: AcquisitionService):
        super().__init__(configuration_set, acquisition_service=acquisition_service)

        # self._validate_job()

    @property
    def total_captures_to_take(self) -> int:
        return self._get_number_of_captures_from_merge_definition(self._configuration_set.processing.merge_definition)

    def _capture_slot_indices(self) -> list[int]:
        # Indices into merge_definition for slots that still need to be captured
        # (i.e. not pre-filled with a kept item from a partial retake and not a QR slot).
        # captures_taken is 0..M-1 over these slots, not 0..N-1 over the full layout.
        return [
            i for i, s in enumerate(self._configuration_set.processing.merge_definition)
            if not s.predefined_image and getattr(s, "slot_type", None) != "qr"
        ]

    def _camera_slot_for_capture(self) -> int | None:
        # Map this-job captures_taken to the original slot index in merge_definition,
        # then look up the assigned camera. Without this mapping, partial retake of
        # slot N would always grab camera_slot_per_capture[0] (the first camera) —
        # which is the wrong camera for any retake of slot index > 0.
        camera_slots = self._configuration_set.processing.camera_slot_per_capture
        if not camera_slots:
            return None
        capture_indices = self._capture_slot_indices()
        if self.captures_taken >= len(capture_indices):
            return None
        original_slot_idx = capture_indices[self.captures_taken]
        if original_slot_idx >= len(camera_slots):
            return None
        slot = camera_slots[original_slot_idx]
        if slot is None or slot < 0:
            return None
        return slot

    def on_enter_counting(self):
        # Multi-angle: align live view with upcoming capture's backend so user
        # sees the camera that's about to shoot during the countdown.
        slot = self._camera_slot_for_capture()
        self._acquisition_service.set_active_live_backend(slot)

        self._acquisition_service.thrill_still()
        self._acquisition_service.signalbackend_configure_optimized_for_hq_preview()

        super().on_enter_counting()

    def on_exit_counting(self):
        super().on_exit_counting()

    def on_enter_capture(self):
        logger.info(f"current capture ({self.captures_taken + 1}/{self.total_captures_to_take}, remaining {self.remaining_captures_to_take - 1})")

        self._acquisition_service.signalbackend_configure_optimized_for_hq_capture()

        backend_index = self._camera_slot_for_capture()
        if backend_index is not None:
            logger.info(f"dual-cam: capture {self.captures_taken + 1} using backend index {backend_index}")
            still_file = self._acquisition_service.wait_for_still_file_from_index(backend_index)
        else:
            still_file = self._acquisition_service.wait_for_still_file()

        captureset = CaptureSet([Capture(still_file)])

        # add to tmp collection
        # update model so it knows the latest number of captures and the machine can react accordingly if finished
        self._capture_sets.append(captureset)

        logger.info(f"captureset {captureset} successful")

    def on_exit_capture(self): ...

    def on_enter_approval(self):
        # set an uuid of capture to approve
        self._approval_id = self._capture_sets[-1].captures[0].uuid

    def on_exit_approval(self, event: Event):
        super().on_exit_approval(event)
        self._approval_id = None  # unset again to avoid showing old imgs accidentally

    def on_enter_completed(self):
        # Restore default live backend — all captures done, no more per-slot
        # routing needed.
        self._acquisition_service.set_active_live_backend(None)
        super().on_enter_completed()

        ## PHASE 1:
        # postprocess each capture individually
        captures_to_process = [capture_set.captures[0] for capture_set in self._capture_sets]
        # list only captured_images from merge_definition (excludes predefined)
        merge_definition_capture_only = [item for item in self._configuration_set.processing.merge_definition if not item.predefined_image]
        phase1_mediaitems: list[Mediaitem] = []

        for index, capture_to_process in enumerate(captures_to_process):
            logger.info(f"postprocessing capture: {capture_to_process=}")

            _config = SingleImageProcessing(
                remove_background=self._configuration_set.processing.capture_remove_background,
                fill_background_enable=self._configuration_set.processing.capture_fill_background_enable,
                fill_background_color=self._configuration_set.processing.capture_fill_background_color,
                img_background_enable=self._configuration_set.processing.capture_img_background_enable,
                img_background_file=self._configuration_set.processing.capture_img_background_file,
                texts_enable=False,
                img_frame_enable=False,
                image_filter=merge_definition_capture_only[index].image_filter if index is not None else PluginFilters("original"),
            )

            mediaitem = self.complete_phase1image(
                capture_to_process.filepath,
                self._configuration_set.jobcontrol.show_individual_captures_in_gallery,
                _config,
            )
            phase1_mediaitems.append(mediaitem)

            logger.info(f"capture {mediaitem=} successful")

        assert len(phase1_mediaitems) > 0

        ## PHASE 2:
        # postprocess job as whole, create collage of single images, video...
        logger.info("start postprocessing phase 2")

        original_filenamepath = Path(filename_str_time()).with_suffix(".jpg")
        phase2_mediaitem = Mediaitem(
            id=uuid4(),
            job_identifier=self._job_identifier,
            media_type=self._media_type,
            session_token=self._session_token,
            unprocessed=Path(PATH_UNPROCESSED, original_filenamepath),
            processed=Path(PATH_PROCESSED, original_filenamepath),
            pipeline_config=self._configuration_set.processing.model_dump(mode="json"),
        )

        process_and_generate_collage([item.processed for item in phase1_mediaitems], phase2_mediaitem)

        assert phase2_mediaitem.unprocessed.is_file()
        assert phase2_mediaitem.processed.is_file()

        # Partial-retake: build full slot-ordered display list. Kept items are resolved
        # by ProcessingService at trigger time and stashed on _kept_items_by_capture_order;
        # new captures come from this job. Frontend gets ALL slots' thumbnails; DbListenter
        # skips kept ids (already persisted) via _skip_db_ids. Auto-GIF (which reads
        # _phase1_mediaitems) also benefits from the merged list.
        kept_items: dict[int, Mediaitem] = getattr(self, "_kept_items_by_capture_order", {}) or {}
        slot_item_ids = getattr(self, "_slot_item_ids", []) or []
        if kept_items and slot_item_ids:
            ordered_phase1: list[Mediaitem] = []
            retake_iter = iter(phase1_mediaitems)
            for capture_order, sid in enumerate(slot_item_ids):
                kept = kept_items.get(capture_order)
                if sid and kept is not None:
                    ordered_phase1.append(kept)
                else:
                    nxt = next(retake_iter, None)
                    if nxt is not None:
                        ordered_phase1.append(nxt)
            for extra in retake_iter:  # defensive: any leftover retake items
                ordered_phase1.append(extra)
            self._skip_db_ids = {kept.id for kept in kept_items.values()}
            self._phase1_mediaitems: list[Mediaitem] = ordered_phase1
            self.set_results([*ordered_phase1, phase2_mediaitem], phase2_mediaitem.id)
        else:
            self._phase1_mediaitems: list[Mediaitem] = phase1_mediaitems
            self.set_results([*phase1_mediaitems, phase2_mediaitem], phase2_mediaitem.id)

    def on_exit_completed(self): ...

    def on_enter_finished(self): ...
