import logging
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, HTTPException, Response, status
from fastapi.responses import FileResponse
from pydantic import BaseModel

from ...container import container
from ...database.models import DimensionTypes
from ...services.collection import MAP_DIMENSION_TO_PIXEL
from ...services.processing import NoUserInputRequestedError
from ...utils.media_resizer import resize

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/processing", tags=["processing"])


@router.get("/approval/{capture_id}", response_class=Response)
def api_get_preview_image_filtered(capture_id: UUID, background_tasks: BackgroundTasks):
    try:
        filepath_in = container.processing_service.get_capture(capture_id).filepath
        filepath_out = Path(NamedTemporaryFile(mode="wb", delete=False, dir="tmp", prefix="approval_img_", suffix=filepath_in.suffix).name)

        resize(filepath_in, filepath_out, MAP_DIMENSION_TO_PIXEL[DimensionTypes.preview])

        background_tasks.add_task(lambda path: path.unlink(), filepath_out)

        return FileResponse(filepath_out)

    except FileNotFoundError as exc:
        # either db_get_image_by_id or open both raise FileNotFoundErrors if file/db entry not found
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{capture_id=} cannot be found. {exc}") from exc
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Error preview: {exc}") from exc


@router.get("/next")
@router.get("/confirm")
def api_cmd_confirm_get():
    try:
        container.processing_service.continue_process()
        return "OK"
    except NoUserInputRequestedError as exc:
        # State machine is not currently waiting for user input — a rapid second tap or
        # late click after auto-confirm. Treat as a no-op rather than surfacing a toast.
        # A generic RuntimeError (e.g. command queue full) falls through to the 500 below.
        logger.info(f"/confirm ignored ({exc})")
        return "IGNORED"
    except Exception as exc:
        logger.critical(exc)
        raise HTTPException(status_code=500, detail=f"something went wrong, Exception: {exc}") from exc


@router.get("/reject")
def api_cmd_reject_get():
    try:
        container.processing_service.reject_capture()
        return "OK"
    except NoUserInputRequestedError as exc:
        # State machine moved on (e.g. user double-tapped Retake) — silently ignore.
        # A generic RuntimeError (e.g. command queue full) falls through to the 500 below.
        logger.info(f"/reject ignored ({exc})")
        return "IGNORED"
    except Exception as exc:
        logger.critical(exc)
        raise HTTPException(status_code=500, detail=f"something went wrong, Exception: {exc}") from exc


@router.get("/abort")
def api_cmd_abort_get():
    try:
        container.processing_service.abort_process()
        return "OK"
    except NoUserInputRequestedError as exc:
        # No job pending input — already finished or already aborted. Silent no-op.
        # A generic RuntimeError (e.g. command queue full) falls through to the 500 below.
        logger.info(f"/abort ignored ({exc})")
        return "IGNORED"
    except Exception as exc:
        logger.critical(exc)
        raise HTTPException(status_code=500, detail=f"something went wrong, Exception: {exc}") from exc


class RetakeSlotRequest(BaseModel):
    action_index: int
    slot_index: int
    kept_item_ids: list[Optional[UUID]]
    action_type: str = "collage"


@router.post("/retake-slot")
def api_retake_slot(req: RetakeSlotRequest):
    try:
        # Abort current job (which is paused at 'present') and wait for it to clear
        container.processing_service.abort_process()
        container.processing_service.wait_until_job_finished()
        # Start new partial-retake job
        container.processing_service.trigger_collage_partial_retake(
            req.action_index,
            req.slot_index,
            req.kept_item_ids,
            action_type=req.action_type,
        )
        return "OK"
    except Exception as exc:
        logger.critical(exc)
        raise HTTPException(status_code=500, detail=f"retake-slot failed: {exc}") from exc
