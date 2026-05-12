"""Example 2nd-level subpackage."""

from fastapi import APIRouter

from . import acquisition, actions, config, debug, filter, mediacollection, printer, processing, session_gallery, share, sse, system

__all__ = [
    "actions",
    "acquisition",
    "config",
    "debug",
    "mediacollection",
    "printer",
    "processing",
    "filter",
    "session_gallery",
    "share",
    "sse",
    "system",
]

router = APIRouter(prefix="/api")
router.include_router(actions.router)
router.include_router(acquisition.router)
router.include_router(config.router)
router.include_router(debug.router)
router.include_router(mediacollection.router)
router.include_router(printer.router)
router.include_router(processing.router)
router.include_router(filter.router)
router.include_router(session_gallery.router)
router.include_router(share.router)
router.include_router(sse.router)
router.include_router(system.router)
