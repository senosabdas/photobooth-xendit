"""
AppConfig class providing central config
file called appconfig_ to avoid conflicts with the singleton appconfig in __init__
"""

import logging
from datetime import datetime

from pydantic import PrivateAttr
from pydantic_settings import SettingsConfigDict

from ... import CONFIG_PATH
from .baseconfig import BaseConfig
from .groups.actions import GroupActions
from .groups.cameras import GroupCameras
from .groups.common import GroupCommon
from .groups.hardwareinputoutput import GroupHardwareInputOutput
from .groups.mediaprocessing import GroupMediaprocessing
from .groups.misc import GroupMisc
from .groups.printer import GroupPrinter
from .groups.share import GroupShare, ShareConfigurationSet, ShareProcessing
from .groups.uisettings import GroupUiSettings
from .groups.email import GroupEmail
from .groups.online_gallery import GroupOnlineGallery
from .groups.r2 import GroupR2
from .groups.xendit import GroupXendit
from .models.trigger import GpioTrigger, KeyboardTrigger, Trigger, UiTrigger

logger = logging.getLogger(__name__)


class AppConfig(BaseConfig):
    """
    AppConfig class glueing all together

    In the case where a value is specified for the same Settings field in multiple ways, the selected value is determined as follows
    (in descending order of priority):

    1 Arguments passed to the Settings class initialiser.
    2 Environment variables, e.g. my_prefix_special_function as described above.
    3 Variables loaded from a dotenv (.env) file.
    4 Variables loaded from the secrets directory.
    5 The default field values for the Settings model.
    """

    model_config = SettingsConfigDict(json_file=f"{CONFIG_PATH}config.json")

    _processed_at: datetime = PrivateAttr(default_factory=datetime.now)  # private attributes

    # groups -> setting items
    common: GroupCommon = GroupCommon()
    actions: GroupActions = GroupActions()
    share: GroupShare = GroupShare()
    mediaprocessing: GroupMediaprocessing = GroupMediaprocessing()
    uisettings: GroupUiSettings = GroupUiSettings()
    backends: GroupCameras = GroupCameras()
    hardwareinputoutput: GroupHardwareInputOutput = GroupHardwareInputOutput()
    misc: GroupMisc = GroupMisc()
    printer: GroupPrinter = GroupPrinter()
    xendit: GroupXendit = GroupXendit()
    r2: GroupR2 = GroupR2()
    email: GroupEmail = GroupEmail()
    online_gallery: GroupOnlineGallery = GroupOnlineGallery()

    def migrate(self):
        """Apply config migrations for existing installs. Called once on startup."""
        changed = False

        # Migration: move printer_name / check_if_printer_is_idle from share
        # actions into the new top-level printer config group.
        # The fields have been removed from ShareProcessing, so we must read the
        # old values directly from the raw JSON file before pydantic drops them.
        if not self.printer.printer_name:
            try:
                import json as _json

                _raw = _json.loads(CONFIG_PATH.joinpath("config.json").read_text(encoding="utf-8"))
                for _action in _raw.get("share", {}).get("actions", []):
                    _pname = _action.get("processing", {}).get("printer_name", "")
                    if _pname:
                        self.printer.printer_name = _pname
                        logger.info(f"migrate: moved printer_name '{_pname}' to printer config")
                        changed = True
                        break
                for _action in _raw.get("share", {}).get("actions", []):
                    if _action.get("processing", {}).get("check_if_printer_is_idle", False):
                        self.printer.check_if_printer_is_idle = True
                        logger.info("migrate: moved check_if_printer_is_idle=True to printer config")
                        changed = True
                        break
            except Exception as _exc:
                logger.warning(f"migrate: could not read old printer settings from config.json: {_exc}")

        # Migration: ensure QR Code share action exists and uses share_type="qr_trigger"
        qr_action_name = "QR Code"
        existing_qr = next((a for a in self.share.actions if a.name == qr_action_name), None)
        if existing_qr and existing_qr.processing.share_type != "qr_trigger":
            logger.info("migrate: fixing QR Code share action to use share_type=qr_trigger")
            existing_qr.processing.share_type = "qr_trigger"
            changed = True
        has_qr = existing_qr is not None
        if not has_qr:
            logger.info("migrate: adding QR Code share action")
            self.share.actions.append(
                ShareConfigurationSet(
                    name=qr_action_name,
                    handles_images_only=False,
                    processing=ShareProcessing(
                        share_type="qr_trigger",
                        share_command="echo qr_trigger",
                        ask_user_for_parameter_input=False,
                        share_blocked_time=3,
                        parameters=[],
                    ),
                    trigger=Trigger(
                        ui_trigger=UiTrigger(show_button=True, title="QR Code", icon="qr_code"),
                        gpio_trigger=GpioTrigger(pin="", trigger_on="pressed"),
                        keyboard_trigger=KeyboardTrigger(keycode=""),
                    ),
                )
            )
            changed = True

        if changed:
            self.persist()
            logger.info("migrate: config updated and persisted")
