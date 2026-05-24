import logging

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from ...container import container

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/config", tags=["config"])

# Map from action type key → uisettings flag name
_ACTION_VISIBILITY_FLAGS = {
    "image": "show_action_image",
    "collage": "show_action_collage",
    "animation": "show_action_animation",
    "video": "show_action_video",
    "multicamera": "show_action_multicamera",
    "livemode": "show_action_livemode",
    "multiangle": "show_action_multiangle",
}


@router.get("")
def api_get_config_current_active():
    data = container.config_service.get_current("app", False)  # returns dict, no secrets
    if hasattr(data, "model_dump"):
        data = data.model_dump(mode="json")

    ui = data.get("uisettings", {})
    actions = data.get("actions", {})
    for action_type, flag in _ACTION_VISIBILITY_FLAGS.items():
        if not ui.get(flag, True):
            for item in actions.get(action_type, []):
                try:
                    item["trigger"]["ui_trigger"]["show_button"] = False
                except (KeyError, TypeError):
                    pass

    return JSONResponse(content=data)
