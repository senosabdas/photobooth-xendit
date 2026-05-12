"""Online Gallery — session ZIP upload to R2 cloud for permanent share links."""

from pydantic import BaseModel, ConfigDict, Field


class GroupOnlineGallery(BaseModel):
    """Online gallery — upload session ZIP files to R2 cloud storage so share/email links
    remain accessible even when the photobooth server is offline."""

    model_config = ConfigDict(title="Online Gallery (Session ZIP)")

    enabled: bool = Field(
        default=False,
        description=(
            "Upload session ZIP files to R2 cloud storage. Requires R2 to be configured "
            "(see R2 settings). When enabled, share/email links use the permanent R2 URL "
            "instead of the local server URL — users can download anytime even after the "
            "photobooth shuts down."
        ),
    )
    upload_path_prefix: str = Field(
        default="session-zips",
        description="R2 key prefix for session ZIPs (e.g. 'session-zips' → bucket/session-zips/<id>.zip).",
    )
    keep_local_after_upload: bool = Field(
        default=False,
        description=(
            "Keep the local ZIP file in tmp/ after a successful R2 upload. Default is false "
            "to save disk space — once uploaded, the local copy is no longer needed."
        ),
    )
    fallback_to_local: bool = Field(
        default=True,
        description=(
            "If R2 upload fails, fall back to a local server URL. Disable to force-fail and "
            "show the user an error instead."
        ),
    )
