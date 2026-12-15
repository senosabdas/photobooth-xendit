import logging
from collections.abc import Mapping
from pathlib import Path
from queue import Empty, Full, Queue
from threading import Event as threadingEvent
from threading import Thread
from typing import TYPE_CHECKING, Literal
from uuid import UUID, uuid4

from statemachine import Event, State

from .. import PATH_CAMERA_ORIGINAL, PATH_PROCESSED, PATH_UNPROCESSED
from ..appconfig import appconfig
from ..plugins import pm as pluggy_pm
from ..utils.exceptions import ProcessMachineOccupiedError
from ..utils.helper import filename_str_time, set_filename_consent
from .acquisition import AcquisitionService
from .base import BaseService
from .collection import MediacollectionService
from .config.groups.actions import MultiImageJobControl
from .information import InformationService
from .mediaprocessing.steps.video import LiveModeLayoutInfo
from .processor.animation import JobModelAnimation
from .processor.base import Capture, JobModelBase
from .processor.collage import JobModelCollage
from .processor.image import JobModelImage
from .processor.livemode import JobModelLiveMode
from .processor.machine.processingmachine import ProcessingMachine, userEvents
from .processor.multicamera import JobModelMulticamera
from .processor.superzoom import JobModelSuperzoom
from .processor.video import JobModelVideo
from .sse import sse_service
from .sse.sse_ import SseEventLivePhotoReady, SseEventProcessStateinfo, SseEventTranslateableFrontendNotification

if TYPE_CHECKING:
    from ..database.models import Mediaitem

logger = logging.getLogger(__name__)


class NoUserInputRequestedError(RuntimeError):
    """A confirm/reject/abort command arrived while the state machine wasn't waiting for input.
    Benign (double-tap or late click after auto-confirm) — callers may treat it as a no-op.
    Distinct from a generic RuntimeError (e.g. command queue full), which is a real failure."""


ActionType = Literal["image", "collage", "animation", "video", "multicamera", "livemode", "multiangle", "superzoom"]
JobModelType = JobModelImage | JobModelCollage | JobModelAnimation | JobModelVideo | JobModelMulticamera | JobModelLiveMode | JobModelSuperzoom
# multiangle reuses JobModelCollage logic; the separate list exists so the UX can present
# it as a distinct action while the per-slot camera_slot_per_capture override drives the
# actual multi-camera capture behaviour.
ACTION_TO_MODEL: Mapping[ActionType, type[JobModelType]] = {
    "image": JobModelImage,
    "collage": JobModelCollage,
    "animation": JobModelAnimation,
    "video": JobModelVideo,
    "multicamera": JobModelMulticamera,
    "livemode": JobModelLiveMode,
    "multiangle": JobModelCollage,
    "superzoom": JobModelSuperzoom,
}


def _extract_layout_info(completed_jobmodel: JobModelBase) -> LiveModeLayoutInfo | None:
    """Extract the print layout from the completed job so livemode can composite into it."""
    # JobModelSuperzoom subclasses JobModelCollage but its SuperzoomProcessing has no
    # merge_definition, so it must be excluded from collage-specific layout extraction.
    if isinstance(completed_jobmodel, JobModelCollage) and not isinstance(completed_jobmodel, JobModelSuperzoom):
        processing = completed_jobmodel._configuration_set.processing
        override_slots = getattr(completed_jobmodel, "_livemode_photo_slots", None)
        slot_item_ids = getattr(completed_jobmodel, "_slot_item_ids", [])
        if override_slots is not None:
            if slot_item_ids:
                # Retake: only include slots that were actually recorded (None in slot_item_ids)
                photo_slots = [
                    slot for i, slot in enumerate(override_slots)
                    if i < len(slot_item_ids) and slot_item_ids[i] is None
                ]
            else:
                photo_slots = override_slots
        else:
            photo_slots = [
                {
                    "pos_x": s.pos_x,
                    "pos_y": s.pos_y,
                    "width": s.width,
                    "height": s.height,
                    "rotate": s.rotate,
                }
                for s in processing.merge_definition
                if s.predefined_image is None and s.slot_type != "qr"
            ]
        return LiveModeLayoutInfo(
            canvas_width=processing.canvas_width,
            canvas_height=processing.canvas_height,
            photo_slots=photo_slots,
            bg_color=(
                "#{:02x}{:02x}{:02x}".format(*[int(v) for v in processing.canvas_fill_background_color.as_rgb_tuple(alpha=False)])
                if processing.canvas_fill_background_enable
                else None
            ),
            bg_image_file=processing.canvas_img_background_file if processing.canvas_img_background_enable else None,
            frame_file=processing.canvas_img_front_file if processing.canvas_img_front_enable else None,
        )
    elif isinstance(completed_jobmodel, JobModelImage):
        processing = completed_jobmodel._configuration_set.processing
        frame_file = processing.img_frame_file if processing.img_frame_enable else None
        cw, ch = 1920, 1280
        if frame_file and Path(frame_file).is_file():
            try:
                from PIL import Image as _PILImage

                with _PILImage.open(frame_file) as _img:
                    cw, ch = _img.size
            except Exception:
                pass
        return LiveModeLayoutInfo(
            canvas_width=cw,
            canvas_height=ch,
            photo_slots=[],
            frame_file=frame_file,
        )
    return None


class DbListenter:
    def __init__(self, mediacollection_service: MediacollectionService):
        self._mediacollection_service = mediacollection_service

    def on_exit_state(self, source: State, target: State, model: JobModelBase):
        if source.id == ProcessingMachine.completed.id:
            if model._result_mediaitems:
                # Skip items that were carried over from a previous job (e.g. kept slots
                # during partial retake) — they're already persisted in the db.
                skip_ids = getattr(model, "_skip_db_ids", set()) or set()
                to_add = [m for m in model._result_mediaitems if m.id not in skip_ids]
                logger.info(f"add {len(to_add)} results to db (skipped {len(model._result_mediaitems) - len(to_add)} pre-existing)")

                for items in to_add:
                    self._mediacollection_service.add_item(items)  # and to the db.


class PluginEventHooks:
    def __init__(self):
        # https://python-statemachine.readthedocs.io/en/latest/actions.html#ordering
        pass

    def before_transition(self, source: State, target: State, event: Event, model: JobModelBase):
        pluggy_pm.hook.sm_before_transition(source=source, target=target, event=event, mediaitem_type=model._media_type)

    def on_exit_state(self, source: State, target: State, event: Event, model: JobModelBase):
        pluggy_pm.hook.sm_on_exit_state(source=source, target=target, event=event, mediaitem_type=model._media_type)

    def on_transition(self, source: State, target: State, event: Event, model: JobModelBase):
        pluggy_pm.hook.sm_on_transition(source=source, target=target, event=event, mediaitem_type=model._media_type)

    def on_enter_state(self, source: State, target: State, event: Event, model: JobModelBase):
        pluggy_pm.hook.sm_on_enter_state(source=source, target=target, event=event, mediaitem_type=model._media_type)

    def after_transition(self, source: State, target: State, event: Event, model: JobModelBase):
        pluggy_pm.hook.sm_after_transition(source=source, target=target, event=event, mediaitem_type=model._media_type)


class FrontendNotifierEventHooks:
    emit_before_transition_to_target = (ProcessingMachine.completed,)  # emit before processing to allow UI show processing on target=completed

    def before_transition(self, source: State, target: State, model):
        if target in self.emit_before_transition_to_target:
            sse_service.dispatch_event(SseEventProcessStateinfo(source=source, target=target, jobmodel=model))

    def after_transition(self, source: State, target: State, model):
        if target not in self.emit_before_transition_to_target:
            logger.debug(f"SSE dispatch: source={source.id!r} target={target.id!r} present_mediaitem_id={model._present_mediaitem_id}")
            sse_service.dispatch_event(SseEventProcessStateinfo(source=source, target=target, jobmodel=model))


class BackgroundJobNotifier:
    """Silent notifier for auto-triggered background jobs (e.g. auto livemode).
    Only emits SSE when results are ready — suppresses counting/capture UI disruption."""

    def before_transition(self, source: State, target: State, model):
        if target == ProcessingMachine.completed:
            sse_service.dispatch_event(SseEventProcessStateinfo(source=source, target=target, jobmodel=model))

    def after_transition(self, source: State, target: State, model):
        if target == ProcessingMachine.finished:
            sse_service.dispatch_event(SseEventProcessStateinfo(source=source, target=target, jobmodel=model))


class LivePhotoRecorder:
    """Records video during each photo countdown (Live Photo — like iPhone Live Photo).
    One recording per countdown cycle; all videos accumulated in video_files list.

    `ensure_recording_started` is called by JobModelBase.start_countdown right before
    the countdown timer starts. This guarantees recording is live before the countdown
    begins ticking — otherwise ffmpeg warm-up (and any preceding camera mode switch)
    eats into the countdown and the saved clip ends up much shorter than the
    configured duration.
    """

    def __init__(self, acquisition_service: AcquisitionService, video_framerate: int = 25):
        self._acquisition = acquisition_service
        self._video_framerate = video_framerate
        self._current_video: Path | None = None
        self.video_files: list[Path] = []

    def ensure_recording_started(self):
        if self._current_video is not None:
            return  # already recording this cycle
        import time as _time
        _t0 = _time.monotonic()
        try:
            self._current_video = self._acquisition.start_recording(video_framerate=self._video_framerate)
            self._record_started_at = _time.monotonic()
            logger.info(
                f"live photo: recording started -> {self._current_video} "
                f"(start_recording blocked {self._record_started_at - _t0:.2f}s)"
            )
        except Exception as exc:
            logger.warning(f"live photo: failed to start recording: {exc}")
            self._current_video = None
            self._record_started_at = None

    def on_exit_counting(self, **kwargs):
        if self._current_video:
            import time as _time
            _elapsed = _time.monotonic() - getattr(self, "_record_started_at", _time.monotonic())
            try:
                self._acquisition.stop_recording()
                self.video_files.append(self._current_video)
                logger.info(
                    f"live photo: recording stopped, total={len(self.video_files)} "
                    f"(wallclock recording window: {_elapsed:.2f}s)"
                )
            except Exception as exc:
                logger.warning(f"live photo: failed to stop recording: {exc}")
            finally:
                self._current_video = None
                self._record_started_at = None

    def on_exit_approval(self, event=None, **kwargs):
        """Discard the last recorded video when a capture is rejected."""
        event_id = getattr(event, "id", None) or getattr(event, "name", None) or str(event)
        if event_id == "reject" and self.video_files:
            rejected = self.video_files.pop()
            try:
                rejected.unlink(missing_ok=True)
            except Exception:
                pass
            logger.info(f"live photo: discarded rejected capture video, remaining={len(self.video_files)}")


class ProcessingService(BaseService):
    def __init__(
        self,
        acquisition_service: AcquisitionService,
        mediacollection_service: MediacollectionService,
        information_service: InformationService,
    ):
        super().__init__()

        self._acquisition_service: AcquisitionService = acquisition_service
        self._mediacollection_service: MediacollectionService = mediacollection_service
        self._information_service: InformationService = information_service

        # objects
        self._workflow_jobmodel: JobModelType | None = None
        self._process_thread: Thread | None = None

        # external commands (next/reject/abort) can be sent from frontend api endpoints or gpio.
        # once a cmd is required, the user answer is queued and read by the job processor to continue as requested
        self._external_cmd_queue: Queue[userEvents] = Queue(maxsize=1)
        self._external_cmd_required: threadingEvent = threadingEvent()

        # set when the job is aborted from the present state (retake flow) to suppress auto-livemode
        self._aborted_from_present: bool = False
        self._live_recorder: LivePhotoRecorder | None = None

    def start(self):
        super().start()

        pass

        super().started()

    def stop(self):
        super().stop()

        pass

        super().stopped()

    def _is_occupied(self) -> bool:
        return self._workflow_jobmodel is not None

    def _check_occupied(self):
        if self._is_occupied():
            # Job ongoing ⌛There is already a job running. Please wait until it finished.
            sse_service.dispatch_event(SseEventTranslateableFrontendNotification(color="negative", message_key="processing.machine_occupied"))
            raise ProcessMachineOccupiedError("bad request, only one request at a time!")

    def is_user_input_requested(self) -> bool:
        """if queue is initialized on _external_cmd_queue, a user request is waited for."""
        return self._external_cmd_required.is_set()

    def _request_user_input(self, timeout: float) -> userEvents:
        # reset queue to new instance to ensure there is nothing old in there for whatever reason...
        self._external_cmd_queue = Queue(1)

        # inform external functions that they should send an event now to the queue
        self._external_cmd_required.set()

        try:
            event = self._external_cmd_queue.get(block=True, timeout=timeout)
            logger.debug(f"user chose {event}")
        except Empty:
            logger.info(f"no user input within {timeout}s so assume to continue next")
            event = "next"
        finally:
            # clear the event queue, which indicates events sending not possible for externals
            pass

        return event

    def _process_fun(self):
        assert self._workflow_jobmodel
        assert self._workflow_jobmodel._status_sm.current_state == ProcessingMachine.initial_state

        try:
            while not self._workflow_jobmodel._status_sm.current_state == ProcessingMachine.finished:
                if self._workflow_jobmodel._status_sm.current_state == ProcessingMachine.approval:
                    assert isinstance(self._workflow_jobmodel._configuration_set.jobcontrol, MultiImageJobControl)

                    event = self._request_user_input(timeout=self._workflow_jobmodel._configuration_set.jobcontrol.approve_autoconfirm_timeout)
                    self._workflow_jobmodel._status_sm.send(event)

                elif self._workflow_jobmodel._status_sm.current_state == ProcessingMachine.capture and isinstance(
                    self._workflow_jobmodel, JobModelVideo
                ):
                    event = self._request_user_input(timeout=self._workflow_jobmodel._configuration_set.processing.video_duration)
                    event = event if event != "reject" else "next"  # force next if reject because reject is not an allowed transition
                    self._workflow_jobmodel._status_sm.send(event)

                elif self._workflow_jobmodel._status_sm.current_state == ProcessingMachine.capture and isinstance(
                    self._workflow_jobmodel, JobModelLiveMode
                ):
                    # recording stopped at countdown end — advance immediately
                    self._workflow_jobmodel._status_sm.send("next")

                elif self._workflow_jobmodel._status_sm.current_state == ProcessingMachine.present and not isinstance(
                    self._workflow_jobmodel, JobModelLiveMode
                ):
                    # Pause here so the frontend can show the review screen.
                    # Auto-continue after 10 s if user doesn't respond.
                    event = self._request_user_input(timeout=10.0)
                    if event == "abort":
                        self._aborted_from_present = True
                        self._workflow_jobmodel._status_sm.send("abort")
                    else:
                        self._workflow_jobmodel._status_sm.send("next")

                else:
                    self._workflow_jobmodel._status_sm.send("next")

        except Exception as exc:
            logger.exception(exc)
            logger.error(f"the job failed, error: {exc}")

            # Error processing the job 😔 Please try again. Check the logs if the error is permanent!
            sse_service.dispatch_event(SseEventTranslateableFrontendNotification(color="negative", message_key="processing.job_failed"))
            sse_service.dispatch_event(SseEventProcessStateinfo(None, None, None))

        finally:
            completed_jobmodel = self._workflow_jobmodel

            _skip_livemode = self._aborted_from_present
            self._aborted_from_present = False  # reset for next job

            # Live Photo: save BEFORE releasing machine so retake lookup finds raw files.
            # Save even when aborted-from-present (retake scenario) — photos were captured successfully.
            # _skip_livemode only suppresses auto background livemode jobs, not recording save.
            recorder = self._live_recorder
            self._live_recorder = None
            if (
                recorder is not None
                and recorder.video_files
                and completed_jobmodel is not None
                and completed_jobmodel._result_mediaitems
            ):
                try:
                    self._save_live_photo_videos(recorder.video_files, completed_jobmodel)
                except Exception as exc:
                    logger.error(f"live photo: failed to save videos: {exc}")
            elif recorder is not None:
                # job was aborted or failed — clean up all temp videos
                for vf in recorder.video_files:
                    try:
                        vf.unlink(missing_ok=True)
                    except Exception:
                        pass
                if recorder._current_video:
                    try:
                        recorder._current_video.unlink(missing_ok=True)
                    except Exception:
                        pass

            # Auto-GIF: generate only when user confirmed (lanjut), not on retake/abort
            if (
                not _skip_livemode
                and completed_jobmodel is not None
            ):
                try:
                    self._generate_auto_gif(completed_jobmodel)
                except Exception as exc:
                    logger.error(f"auto_gif: failed to generate: {exc}")

            # Multi-angle: ensure live-view override is cleared on error/abort paths
            # too. on_enter_completed clears it on the happy path; this is the safety net.
            try:
                self._acquisition_service.set_active_live_backend(None)
            except Exception:
                pass

            # Release machine AFTER all post-processing — prevents race conditions
            self._workflow_jobmodel = None

    def _generate_auto_gif(self, completed_jobmodel: JobModelBase):
        """Generate animated GIF/MP4 from collage phase1 captures after user confirms."""
        from PIL import Image as PILImage

        from ..database.models import Mediaitem, MediaitemTypes
        from .config.groups.actions import AnimationProcessing
        from .config.models.models import AnimationMergeDefinition
        from .mediaprocessing.processes import process_and_generate_animation, process_and_generate_animation_as_mp4
        from .processor.collage import JobModelCollage

        if not appconfig.misc.auto_gif_from_collage:
            return
        # Superzoom subclasses JobModelCollage but already emits its own MP4; skip the
        # collage auto-GIF path so it doesn't produce a spurious GIF from wide+tele stills.
        if not isinstance(completed_jobmodel, JobModelCollage) or isinstance(completed_jobmodel, JobModelSuperzoom):
            return

        phase1_mediaitems = getattr(completed_jobmodel, "_phase1_mediaitems", [])
        if len(phase1_mediaitems) < 2:
            return

        with PILImage.open(phase1_mediaitems[0].processed) as _img:
            gif_w, gif_h = _img.size

        gif_suffix = appconfig.mediaprocessing.fileformat_animations
        gif_path = Path(filename_str_time()).with_suffix(f".{gif_suffix}")
        gif_mediaitem = Mediaitem(
            id=uuid4(),
            job_identifier=completed_jobmodel._job_identifier,
            media_type=MediaitemTypes.animation,
            unprocessed=Path(PATH_UNPROCESSED, gif_path),
            processed=Path(PATH_PROCESSED, gif_path),
            session_token=completed_jobmodel._session_token,
            pipeline_config=AnimationProcessing(
                canvas_width=gif_w,
                canvas_height=gif_h,
                merge_definition=[
                    AnimationMergeDefinition(duration=appconfig.misc.auto_gif_frame_duration_ms)
                    for _ in phase1_mediaitems
                ],
            ).model_dump(mode="json"),
        )

        if appconfig.mediaprocessing.fileformat_animations == "mp4":
            process_and_generate_animation_as_mp4([m.processed for m in phase1_mediaitems], gif_mediaitem)
        else:
            process_and_generate_animation([m.processed for m in phase1_mediaitems], gif_mediaitem)

        self._mediacollection_service.add_item(gif_mediaitem)
        logger.info(f"auto_gif: generated {gif_mediaitem.processed} from {len(phase1_mediaitems)} captures")

        sse_service.dispatch_event(SseEventLivePhotoReady(
            mediaitem_id=str(gif_mediaitem.id),
            ext=gif_mediaitem.processed.suffix.lstrip("."),
        ))

        if appconfig.mediaprocessing.also_export_animation_as_mp4 and gif_suffix != "mp4":
            mp4_path = Path(filename_str_time()).with_suffix(".mp4")
            mp4_mediaitem = Mediaitem(
                id=uuid4(),
                job_identifier=completed_jobmodel._job_identifier,
                media_type=MediaitemTypes.animation,
                unprocessed=Path(PATH_UNPROCESSED, mp4_path),
                processed=Path(PATH_PROCESSED, mp4_path),
                pipeline_config=gif_mediaitem.pipeline_config,
                session_token=completed_jobmodel._session_token,
            )
            process_and_generate_animation_as_mp4([m.processed for m in phase1_mediaitems], mp4_mediaitem)
            self._mediacollection_service.add_item(mp4_mediaitem)
            logger.info(f"auto_gif mp4: generated {mp4_mediaitem.processed}")
            sse_service.dispatch_event(SseEventLivePhotoReady(
                mediaitem_id=str(mp4_mediaitem.id),
                ext="mp4",
            ))

    def _save_live_photo_videos(self, video_files: list[Path], completed_jobmodel: JobModelBase):
        """Process and persist live-photo videos recorded during countdowns.
        Multi-slot collage: composite all per-slot videos into one combined layout video.
        Single image: save one video with the image layout."""
        import shutil

        from ..database.models import Mediaitem, MediaitemTypes
        from .config.groups.actions import LiveModeProcessing
        from .mediaprocessing.context import VideoContext
        from .mediaprocessing.pipeline import Pipeline
        from .mediaprocessing.processes import composite_slot_videos, process_livemode_video
        from .mediaprocessing.steps.video import BoomerangStep, VideoRepeatStep

        full_layout = _extract_layout_info(completed_jobmodel)

        try:
            pipeline_cfg = appconfig.actions.livemode[appconfig.misc.livemode_auto_config_index].processing.model_dump(mode="json")
        except Exception:
            pipeline_cfg = LiveModeProcessing().model_dump(mode="json")

        # Effective per-slot countdown (matches the unified rule in JobModelBase.start_countdown)
        def _effective_countdown(jc) -> float:
            try:
                cd = float(getattr(jc, "countdown_capture", 0.0) or 0.0)
            except Exception:
                cd = 0.0
            try:
                cd2 = float(getattr(jc, "countdown_capture_second_following", 0.0) or 0.0)
            except Exception:
                cd2 = 0.0
            return max(cd, cd2) or 10.0

        slot_item_ids_raw = getattr(completed_jobmodel, "_slot_item_ids", []) or []
        all_slots_raw = getattr(completed_jobmodel, "_livemode_photo_slots", None)
        # Retake = original layout was attached AND at least one slot was kept (id != None)
        is_partial_retake = (
            bool(slot_item_ids_raw)
            and any(s for s in slot_item_ids_raw)
            and full_layout is not None
            and all_slots_raw is not None
        )

        n_slots = len(full_layout.photo_slots) if full_layout else 0
        use_multi = (
            not is_partial_retake
            and len(video_files) > 1
            and full_layout is not None
            and n_slots >= len(video_files)
        )

        if use_multi:
            # Composite all N slot videos into one combined layout video
            valid_files = [vf for vf in video_files if vf.is_file()]
            if not valid_files:
                logger.warning("live photo: no valid video files for multi-slot composite")
                return

            # Trim slots to match available videos
            if len(valid_files) < n_slots:
                full_layout = LiveModeLayoutInfo(
                    canvas_width=full_layout.canvas_width,
                    canvas_height=full_layout.canvas_height,
                    photo_slots=full_layout.photo_slots[:len(valid_files)],
                    bg_color=full_layout.bg_color,
                    bg_image_file=full_layout.bg_image_file,
                    frame_file=full_layout.frame_file,
                )

            _countdown_dur = _effective_countdown(completed_jobmodel._configuration_set.jobcontrol)
            combined_tmp = composite_slot_videos(valid_files, full_layout, max_duration=_countdown_dur)

            # Apply boomerang/repeat to the combined video
            lm_config = LiveModeProcessing(**pipeline_cfg)
            context = VideoContext(combined_tmp)
            steps = []
            if lm_config.boomerang:
                steps.append(BoomerangStep(lm_config.boomerang_speed))
            if lm_config.repeat_count > 1:
                steps.append(VideoRepeatStep(lm_config.repeat_count))
            if steps:
                Pipeline(*steps)(context)
            final_video = context.video_processed if context.video_processed else context.video_in

            original_filenamepath = Path(filename_str_time()).with_suffix(".mp4")
            captured_original = Path(PATH_CAMERA_ORIGINAL, original_filenamepath)
            shutil.move(str(final_video), str(captured_original))

            mediaitem = Mediaitem(
                id=uuid4(),
                job_identifier=completed_jobmodel._job_identifier,
                media_type=MediaitemTypes.video,
                unprocessed=Path(PATH_UNPROCESSED, original_filenamepath),
                processed=Path(PATH_PROCESSED, original_filenamepath),
                captured_original=captured_original,
                pipeline_config=pipeline_cfg,
                session_token=completed_jobmodel._session_token,
            )
            shutil.copy2(str(captured_original), str(mediaitem.unprocessed))
            shutil.copy2(str(mediaitem.unprocessed), str(mediaitem.processed))

            self._mediacollection_service.add_item(mediaitem)
            logger.info(f"live photo: multi-slot video saved {mediaitem.processed}")

            sse_service.dispatch_event(SseEventLivePhotoReady(
                mediaitem_id=str(mediaitem.id),
                ext=mediaitem.processed.suffix.lstrip("."),
            ))

            # Save per-slot raw videos for potential retake use
            job_id_str = str(completed_jobmodel._job_identifier)
            for i, vf in enumerate(valid_files):
                slot_raw_dst = Path(PATH_CAMERA_ORIGINAL, f"live_raw_{job_id_str}_{i}.mp4")
                try:
                    shutil.copy2(vf, slot_raw_dst)
                    logger.info(f"live photo: saved slot raw video {i} → {slot_raw_dst}")
                except Exception as exc:
                    logger.warning(f"live photo: failed to persist slot raw video {i}: {exc}")

            # Clean up raw per-slot temp files
            for vf in video_files:
                try:
                    vf.unlink(missing_ok=True)
                except Exception:
                    pass

        elif is_partial_retake:
            # Composite ALL original slots: kept → original raw video, retaken → new recording.
            # Multiple retakes in one job are mapped in order: the i-th None entry in
            # slot_item_ids_raw consumes the i-th file in video_files.
            assert all_slots_raw is not None  # checked by is_partial_retake
            orig_job_id_str = None
            for sid in slot_item_ids_raw:
                if sid:
                    try:
                        orig_item = self._mediacollection_service.get_item(UUID(sid))
                        orig_job_id_str = str(orig_item.job_identifier)
                        break
                    except Exception:
                        pass

            logger.info(
                f"live photo: retake — orig_job_id={orig_job_id_str}, "
                f"slot_item_ids={slot_item_ids_raw}, retake_videos={len(video_files)}"
            )

            per_slot_videos: list[Path | None] = []
            retake_iter = iter(video_files)
            for idx in range(len(all_slots_raw)):
                kept_id = slot_item_ids_raw[idx] if idx < len(slot_item_ids_raw) else None
                if kept_id:
                    raw_path = (
                        Path(PATH_CAMERA_ORIGINAL, f"live_raw_{orig_job_id_str}_{idx}.mp4")
                        if orig_job_id_str else None
                    )
                    if raw_path and raw_path.is_file():
                        per_slot_videos.append(raw_path)
                        logger.info(f"live photo: retake slot {idx} kept ← {raw_path}")
                    else:
                        per_slot_videos.append(None)
                        logger.warning(f"live photo: retake slot {idx} kept but raw not found ({raw_path})")
                else:
                    new_vid = next(retake_iter, None)
                    if new_vid:
                        per_slot_videos.append(new_vid)
                        logger.info(f"live photo: retake slot {idx} retaken ← {new_vid}")
                    else:
                        per_slot_videos.append(None)
                        logger.warning(f"live photo: retake slot {idx} retaken but no recording")

            valid_pairs = [(slot, vid) for slot, vid in zip(all_slots_raw, per_slot_videos, strict=False) if vid and vid.is_file()]
            if not valid_pairs:
                logger.warning("live photo: retake — no valid per-slot videos found, skipping composite")
            else:
                valid_slots = [p[0] for p in valid_pairs]
                valid_vids = [p[1] for p in valid_pairs]

                retake_layout = LiveModeLayoutInfo(
                    canvas_width=full_layout.canvas_width,
                    canvas_height=full_layout.canvas_height,
                    photo_slots=valid_slots,
                    bg_color=full_layout.bg_color,
                    bg_image_file=full_layout.bg_image_file,
                    frame_file=full_layout.frame_file,
                )

                _countdown_dur = _effective_countdown(completed_jobmodel._configuration_set.jobcontrol)
                combined_tmp = composite_slot_videos(valid_vids, retake_layout, max_duration=_countdown_dur)

                lm_config = LiveModeProcessing(**pipeline_cfg)
                context = VideoContext(combined_tmp)
                steps = []
                if lm_config.boomerang:
                    steps.append(BoomerangStep(lm_config.boomerang_speed))
                if lm_config.repeat_count > 1:
                    steps.append(VideoRepeatStep(lm_config.repeat_count))
                if steps:
                    Pipeline(*steps)(context)
                final_video = context.video_processed if context.video_processed else context.video_in

                original_filenamepath = Path(filename_str_time()).with_suffix(".mp4")
                captured_original = Path(PATH_CAMERA_ORIGINAL, original_filenamepath)
                shutil.move(str(final_video), str(captured_original))

                mediaitem = Mediaitem(
                    id=uuid4(),
                    job_identifier=completed_jobmodel._job_identifier,
                    media_type=MediaitemTypes.video,
                    unprocessed=Path(PATH_UNPROCESSED, original_filenamepath),
                    processed=Path(PATH_PROCESSED, original_filenamepath),
                    captured_original=captured_original,
                    pipeline_config=pipeline_cfg,
                    session_token=completed_jobmodel._session_token,
                )
                shutil.copy2(str(captured_original), str(mediaitem.unprocessed))
                shutil.copy2(str(mediaitem.unprocessed), str(mediaitem.processed))

                self._mediacollection_service.add_item(mediaitem)
                logger.info(f"live photo: retake composite video saved {mediaitem.processed}")

                sse_service.dispatch_event(SseEventLivePhotoReady(
                    mediaitem_id=str(mediaitem.id),
                    ext=mediaitem.processed.suffix.lstrip("."),
                ))

            # Clean up retake temp videos
            for vf in video_files:
                try:
                    vf.unlink(missing_ok=True)
                except Exception:
                    pass

        else:
            # Single image (or fallback): one video per entry
            for slot_idx, video_file in enumerate(video_files):
                if not video_file.is_file():
                    logger.warning(f"live photo: video file missing {video_file}, skipping")
                    continue

                original_filenamepath = Path(f"{filename_str_time()}_{slot_idx}").with_suffix(".mp4")
                captured_original = video_file.rename(Path(PATH_CAMERA_ORIGINAL, original_filenamepath))

                mediaitem = Mediaitem(
                    id=uuid4(),
                    job_identifier=completed_jobmodel._job_identifier,
                    media_type=MediaitemTypes.video,
                    unprocessed=Path(PATH_UNPROCESSED, original_filenamepath),
                    processed=Path(PATH_PROCESSED, original_filenamepath),
                    captured_original=captured_original,
                    pipeline_config=pipeline_cfg,
                    session_token=completed_jobmodel._session_token,
                )

                process_livemode_video(captured_original, mediaitem, layout_info=full_layout)

                assert mediaitem.unprocessed.is_file()
                assert mediaitem.processed.is_file()

                self._mediacollection_service.add_item(mediaitem)
                logger.info(f"live photo: video {slot_idx + 1}/{len(video_files)} saved {mediaitem.processed}")

                sse_service.dispatch_event(SseEventLivePhotoReady(
                    mediaitem_id=str(mediaitem.id),
                    ext=mediaitem.processed.suffix.lstrip("."),
                ))

    def initial_emit(self):
        # on init if never a job ran, model could not be avail.
        # if a job is currently running and during that a client connects, if will receive the self.model
        if self._workflow_jobmodel:
            source = self._workflow_jobmodel._status_sm.current_state
            target = self._workflow_jobmodel._status_sm.current_state
            sse_service.dispatch_event(SseEventProcessStateinfo(source, target, self._workflow_jobmodel))

    def trigger_action(
        self,
        action_type: ActionType,
        action_index: int = 0,
        consent_share: bool = False,
        layout_info: LiveModeLayoutInfo | None = None,
    ):
        ## preflight checks
        self._check_occupied()

        if action_type == "livemode" and layout_info is not None:
            jobmodel = JobModelLiveMode(
                configuration_set=appconfig.actions.livemode[action_index],
                acquisition_service=self._acquisition_service,
                layout_info=layout_info,
            )
        else:
            jobmodel = ACTION_TO_MODEL[action_type](
                configuration_set=getattr(appconfig.actions, action_type)[action_index],
                acquisition_service=self._acquisition_service,
            )

        from .session_service import session_service
        jobmodel._session_token = session_service.get_active_token()

        logger.info(f"trigger {action_type=}, {action_index=}, {consent_share=}, starting job model: {jobmodel=}")
        self._workflow_jobmodel = jobmodel

        # add listener to the job
        is_auto_background = action_type == "livemode" and layout_info is not None
        notifier = BackgroundJobNotifier() if is_auto_background else FrontendNotifierEventHooks()
        self._workflow_jobmodel._status_sm.add_listener(notifier)
        self._workflow_jobmodel._status_sm.add_listener(PluginEventHooks())
        self._workflow_jobmodel._status_sm.add_listener(DbListenter(self._mediacollection_service))

        # Live Photo: record video during photo countdown (not for video/livemode/multicamera jobs)
        # Multi-angle is included so each slot's countdown records a clip from that slot's
        # active backend (DSLR or webcam) — AcquisitionService.start_recording follows the
        # _active_live_backend_override that JobModelCollage.on_enter_counting sets.
        self._live_recorder = None
        if appconfig.misc.livemode_auto_enabled and action_type in ("image", "collage", "animation", "multiangle", "superzoom"):
            _fps = 25
            try:
                _fps = appconfig.actions.livemode[appconfig.misc.livemode_auto_config_index].processing.video_framerate
            except Exception:
                pass
            self._live_recorder = LivePhotoRecorder(self._acquisition_service, video_framerate=_fps)
            # Direct coupling: start_countdown() pre-warms ffmpeg via this attribute so
            # recording is live before the timer begins. add_listener still runs on_exit_counting
            # (stop recording) and on_exit_approval (discard rejected capture).
            self._workflow_jobmodel._live_recorder = self._live_recorder
            self._workflow_jobmodel._status_sm.add_listener(self._live_recorder)

        ## run in separate thread
        set_filename_consent(consent_share)

        def _run():
            try:
                self._process_fun()
            finally:
                set_filename_consent(False)

        self._process_thread = Thread(name="_processingservice_thread", target=_run, args=(), daemon=True)
        self._process_thread.start()

        self._information_service.stats_counter_increment(action_type)

    def trigger_collage_partial_retake(
        self,
        action_index: int,
        slot_index: int,
        kept_item_ids: list[UUID | None],
        consent_share: bool = False,
        action_type: str = "collage",
    ):
        """Start a collage job that only re-captures slot_index; pre-fills all other slots from kept items."""
        self._check_occupied()

        _action_list = getattr(appconfig.actions, action_type if action_type in ("collage", "multiangle") else "collage")
        base_config = _action_list[action_index]
        config = base_config.model_copy(deep=True)

        # Map capture-order indices to merge_definition indices (skip predefined/qr slots)
        capture_slot_indices = [
            i for i, s in enumerate(config.processing.merge_definition)
            if not s.predefined_image and getattr(s, "slot_type", None) != "qr"
        ]

        # Snapshot all original photo-slot positions BEFORE overriding with kept captures,
        # so auto-livemode still uses the full layout (all N slots, not just the retaken 1).
        original_photo_slots = [
            {"pos_x": config.processing.merge_definition[mi].pos_x,
             "pos_y": config.processing.merge_definition[mi].pos_y,
             "width": config.processing.merge_definition[mi].width,
             "height": config.processing.merge_definition[mi].height,
             "rotate": config.processing.merge_definition[mi].rotate}
            for mi in capture_slot_indices
        ]

        # Resolve kept items once and stash them, so on_enter_completed can append them
        # to the result list (in slot order) without re-fetching from db.
        kept_items_by_capture_order: dict[int, Mediaitem] = {}
        for capture_order, merge_idx in enumerate(capture_slot_indices):
            if capture_order >= len(kept_item_ids):
                break
            item_id = kept_item_ids[capture_order]
            if item_id is None:
                continue  # this is the slot being re-captured
            item = self._mediacollection_service.get_item(item_id)
            kept_items_by_capture_order[capture_order] = item
            # bypass Pydantic FilePath validator — file is guaranteed to exist
            object.__setattr__(config.processing.merge_definition[merge_idx], "predefined_image", item.processed)

        jobmodel = JobModelCollage(
            configuration_set=config,
            acquisition_service=self._acquisition_service,
        )
        # Attach original slot layout so _extract_layout_info uses all N positions
        jobmodel._livemode_photo_slots = original_photo_slots
        # Expose kept item IDs so frontend preview can show kept photos in correct slots
        jobmodel._slot_item_ids = [str(id) if id else None for id in kept_item_ids]
        # Pre-resolved kept Mediaitem objects (capture_order → Mediaitem) so
        # JobModelCollage.on_enter_completed can rebuild full slot-ordered phase1 list
        # for the UI thumbnail preview.
        jobmodel._kept_items_by_capture_order = kept_items_by_capture_order

        logger.info(f"trigger partial retake: {action_index=}, {slot_index=}, job: {jobmodel=}")
        self._workflow_jobmodel = jobmodel

        self._workflow_jobmodel._status_sm.add_listener(FrontendNotifierEventHooks())
        self._workflow_jobmodel._status_sm.add_listener(PluginEventHooks())
        self._workflow_jobmodel._status_sm.add_listener(DbListenter(self._mediacollection_service))

        self._live_recorder = None
        if appconfig.misc.livemode_auto_enabled:
            _fps = 25
            try:
                _fps = appconfig.actions.livemode[appconfig.misc.livemode_auto_config_index].processing.video_framerate
            except Exception:
                pass
            self._live_recorder = LivePhotoRecorder(self._acquisition_service, video_framerate=_fps)
            self._workflow_jobmodel._live_recorder = self._live_recorder
            self._workflow_jobmodel._status_sm.add_listener(self._live_recorder)

        set_filename_consent(consent_share)

        def _run():
            try:
                self._process_fun()
            finally:
                set_filename_consent(False)

        self._process_thread = Thread(name="_processingservice_thread", target=_run, daemon=True)
        self._process_thread.start()

        self._information_service.stats_counter_increment("collage")

    def wait_until_job_finished(self):
        if self._process_thread is None:
            raise RuntimeError("no job running currently to wait for")

        self._process_thread.join()

    def get_capture(self, capture_id: UUID) -> Capture:
        if not self._workflow_jobmodel:
            raise RuntimeError("no job ongoing, cannot get capture!")

        flattened_captures_list = [x for xs in self._workflow_jobmodel._capture_sets for x in xs.captures]

        for capture in flattened_captures_list:
            if capture.uuid == capture_id:
                return capture

        raise FileNotFoundError(f"cannot find {capture_id} in capture_set")

    def queue_external_event(self, event: userEvents):
        if not self._external_cmd_required.is_set():
            raise NoUserInputRequestedError("currently no user input is requested!")

        try:
            self._external_cmd_queue.put_nowait(event)
            self._external_cmd_required.clear()
        except Full as exc:
            raise RuntimeError("cannot send the command because the queue is full") from exc

    def continue_process(self):
        self.queue_external_event("next")

    def reject_capture(self):
        self.queue_external_event("reject")

    def abort_process(self):
        self.queue_external_event("abort")

    def force_end_session(self, wait_seconds: float = 3.0) -> bool:
        """Forcefully terminate any in-flight job and reset workflow state.

        Used by explicit end-session flow so the next session starts fresh.
        Returns True if state was cleared, False if nothing was running.

        Strategy:
        - If user input is awaited (approval/present state), send "abort" so the
          job thread unwinds cleanly through its finally block (saves nothing,
          clears _workflow_jobmodel).
        - Otherwise (mid-capture/countdown), null out _workflow_jobmodel and
          dispatch a state-reset SSE so frontend forgets the old job. The
          worker thread will raise AttributeError on its next loop, log it,
          and exit through the finally (which is idempotent).
        - Always emit SseEventProcessStateinfo(None, None, None) so any client
          (including one that just reconnected) sees a clean workflow.
        """
        if self._workflow_jobmodel is None:
            return False

        try:
            if self._external_cmd_required.is_set():
                try:
                    self.abort_process()
                except Exception as exc:
                    logger.warning(f"force_end_session: abort_process raised {exc}, falling back to direct clear")
                    self._workflow_jobmodel = None
                else:
                    if self._process_thread and self._process_thread.is_alive():
                        self._process_thread.join(timeout=wait_seconds)
            else:
                logger.info("force_end_session: no user input awaited, clearing workflow directly")
                self._workflow_jobmodel = None
        finally:
            # Reset queue/event so the next trigger_action starts clean.
            self._external_cmd_required.clear()
            self._external_cmd_queue = Queue(1)
            self._aborted_from_present = False
            self._live_recorder = None
            # Clear any multi-angle live-view override so the next session
            # starts on the default backend.
            try:
                self._acquisition_service.set_active_live_backend(None)
            except Exception:
                pass
            try:
                sse_service.dispatch_event(SseEventProcessStateinfo(None, None, None))
            except Exception as exc:
                logger.warning(f"force_end_session: dispatch reset event failed: {exc}")

        return True
