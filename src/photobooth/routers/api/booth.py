"""Booth status API — public endpoint to check if booth is busy."""

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from ...services.session_service import session_service

booth_router = APIRouter(prefix="/api/booth", tags=["booth"])


def _path_to_userdata_url(path) -> str | None:
    """Convert a FilePath/str config path to a /userdata/... URL for the front-end."""
    if not path:
        return None
    rel = str(path).replace("\\", "/")
    if rel.startswith("userdata/"):
        rel = rel[len("userdata/"):]
    return f"/userdata/{rel}"


@booth_router.get("/status")
def get_booth_status():
    """Public endpoint: returns whether booth is currently busy (active session exists)."""
    return JSONResponse(
        content={
            "busy": session_service.is_busy(),
            "active_sessions": session_service.active_session_count(),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
        headers={"Access-Control-Allow-Origin": "*"},
    )


@booth_router.get("/capture-options/{action_type}")
def get_capture_options(action_type: str):
    """Public endpoint: returns configured action options (index, name, frame_url, num_captures)
    for a given action type ('image' or 'collage'). Used by the frame selector modal."""
    from ...appconfig import appconfig

    if action_type not in ("image", "collage", "multiangle"):
        return JSONResponse(content=[], status_code=200)

    configs = getattr(appconfig.actions, action_type, [])
    result = []
    for i, cfg in enumerate(configs):
        frame_url = None
        num_captures = 1
        slots = []
        canvas_width = 0
        canvas_height = 0
        bg_color = None
        camera_slot_per_capture: list[int] = []

        if action_type == "image":
            if cfg.processing.img_frame_enable and cfg.processing.img_frame_file:
                frame_url = _path_to_userdata_url(cfg.processing.img_frame_file)
            if cfg.processing.fill_background_enable:
                bg_color = cfg.processing.fill_background_color.as_hex()

        # multiangle shares the CollageProcessing schema (merge_definition + canvas),
        # so it's rendered identically to collage in the picker.
        elif action_type in ("collage", "multiangle"):
            if cfg.processing.canvas_img_front_enable and cfg.processing.canvas_img_front_file:
                frame_url = _path_to_userdata_url(cfg.processing.canvas_img_front_file)
            if cfg.processing.canvas_fill_background_enable:
                bg_color = cfg.processing.canvas_fill_background_color.as_hex()
            num_captures = sum(1 for m in cfg.processing.merge_definition if not m.predefined_image)
            slots = [
                {
                    "pos_x": m.pos_x,
                    "pos_y": m.pos_y,
                    "width": m.width,
                    "height": m.height,
                    "predefined_image": _path_to_userdata_url(m.predefined_image),
                }
                for m in cfg.processing.merge_definition
            ]
            canvas_width = cfg.processing.canvas_width
            canvas_height = cfg.processing.canvas_height
            camera_slot_per_capture = list(getattr(cfg.processing, "camera_slot_per_capture", []) or [])

        result.append({
            "index": i,
            "name": cfg.trigger.ui_trigger.title or cfg.name or f"Option {i + 1}",
            "group": cfg.trigger.ui_trigger.group or "",
            "frame_url": frame_url,
            "bg_color": bg_color,
            "num_captures": num_captures,
            "slots": slots,
            "canvas_width": canvas_width,
            "canvas_height": canvas_height,
            "camera_slot_per_capture": camera_slot_per_capture,
        })

    return JSONResponse(content=result)


def _capture_options_with_frames(action_type: str) -> list[dict]:
    """Shared helper: return options with name, group, frame_url, canvas dims, and slots."""
    from ...appconfig import appconfig

    configs = getattr(appconfig.actions, action_type, [])
    items = []
    for i, cfg in enumerate(configs):
        frame_url = None
        canvas_width = 0
        canvas_height = 0
        slots = []

        bg_color = None

        if action_type == "image":
            if cfg.processing.img_frame_enable and cfg.processing.img_frame_file:
                frame_url = _path_to_userdata_url(cfg.processing.img_frame_file)
            if cfg.processing.fill_background_enable:
                bg_color = cfg.processing.fill_background_color.as_hex()
            # single image: portrait 3:4, one full-canvas photo slot
            slots = [{"pos_x": 0, "pos_y": 0, "width": 3, "height": 4, "predefined_image": None}]
            canvas_width = 3
            canvas_height = 4

        elif action_type in ("collage", "multiangle"):
            if cfg.processing.canvas_img_front_enable and cfg.processing.canvas_img_front_file:
                frame_url = _path_to_userdata_url(cfg.processing.canvas_img_front_file)
            if cfg.processing.canvas_fill_background_enable:
                bg_color = cfg.processing.canvas_fill_background_color.as_hex()
            canvas_width = cfg.processing.canvas_width or 1920
            canvas_height = cfg.processing.canvas_height or 1080
            slots = [
                {
                    "pos_x": m.pos_x,
                    "pos_y": m.pos_y,
                    "width": m.width,
                    "height": m.height,
                    "predefined_image": _path_to_userdata_url(m.predefined_image),
                }
                for m in cfg.processing.merge_definition
            ]

        items.append({
            "index": i,
            "name": cfg.trigger.ui_trigger.title or cfg.name or f"Option {i + 1}",
            "group": cfg.trigger.ui_trigger.group or "",
            "frame_url": frame_url,
            "bg_color": bg_color,
            "canvas_width": canvas_width,
            "canvas_height": canvas_height,
            "slots": slots,
        })
    return items


@booth_router.get("/group-assignments")
def get_group_assignments():
    """Returns current group assignments for all image and collage actions."""
    return JSONResponse(content={
        "image": _capture_options_with_frames("image"),
        "collage": _capture_options_with_frames("collage"),
    })


@booth_router.delete("/layout/{action_type}/{index}")
async def delete_layout(action_type: str, index: int):
    """Deletes a capture action by index and persists config."""
    from ...appconfig import appconfig
    from ...container import container

    if action_type not in ("image", "collage", "multiangle"):
        raise HTTPException(status_code=400, detail="Invalid action type")

    current: dict = appconfig.get_current(secrets_is_allowed=True)
    action_list = current.get("actions", {}).get(action_type, [])

    if not (0 <= index < len(action_list)):
        raise HTTPException(status_code=404, detail="Layout not found")

    action_list.pop(index)

    try:
        container.config_service.validate_and_set_current_and_persist("app", current)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return JSONResponse(content={"ok": True})


@booth_router.patch("/group-assignments")
async def save_group_assignments(body: dict[str, Any]):
    """Updates only the group field for image/collage actions and persists config."""
    from ...appconfig import appconfig
    from ...container import container

    current: dict = appconfig.get_current(secrets_is_allowed=True)

    for action_type in ("image", "collage"):
        for item in body.get(action_type, []):
            idx = item.get("index")
            group = str(item.get("group", "")).strip()
            action_list = current.get("actions", {}).get(action_type, [])
            if isinstance(idx, int) and 0 <= idx < len(action_list):
                action_list[idx]["trigger"]["ui_trigger"]["group"] = group

    try:
        container.config_service.validate_and_set_current_and_persist("app", current)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return JSONResponse(content={"ok": True})
