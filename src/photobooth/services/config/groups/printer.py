"""Printer configuration group."""

from pydantic import BaseModel, ConfigDict, Field


class GroupPrinter(BaseModel):
    """Configure the printer used for all print share actions."""

    model_config = ConfigDict(title="Printer Setup")

    printer_name: str = Field(
        default="",
        description="Primary printer. Injected as {printer_name} in share/print commands and used for idle checks.",
        json_schema_extra={"list_api": "/api/admin/enumerate/printers"},
    )
    printer_name_2: str = Field(
        default="",
        description="Secondary printer. Injected as {printer_name_2} in share/print commands. Useful for routing specific share actions to a different printer.",
        json_schema_extra={"list_api": "/api/admin/enumerate/printers"},
    )
    check_if_printer_is_idle: bool = Field(
        default=False,
        description=(
            "Before printing, check that the printer is idle. "
            "Prevents flooding the print spooler when the printer is busy, out of paper, or offline."
        ),
    )
