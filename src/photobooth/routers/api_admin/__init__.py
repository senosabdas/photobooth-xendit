"""Example 2nd-level subpackage."""

from fastapi import APIRouter, Depends

from ..auth_dependencies_bearer import get_current_active_user
from . import analytics, auth, camera, config, digicam, email, enumerate, files, information, multicamera, online_gallery, share

__all__ = [
    "analytics",
    "auth",
    "camera",
    "config",  # refers to the 'config.py' file
    "digicam",
    "email",
    "enumerate",
    "files",
    "information",
    "multicamera",
    "online_gallery",
    "share",
]

router = APIRouter(prefix="/api/admin")
router.include_router(auth.router)
router.include_router(enumerate.router)  # public — device/file listing, not sensitive
router.include_router(camera.router, dependencies=[Depends(get_current_active_user)])
router.include_router(digicam.router, dependencies=[Depends(get_current_active_user)])
router.include_router(analytics.router, dependencies=[Depends(get_current_active_user)])
router.include_router(config.router, dependencies=[Depends(get_current_active_user)])
router.include_router(email.router, dependencies=[Depends(get_current_active_user)])
router.include_router(files.router, dependencies=[Depends(get_current_active_user)])
router.include_router(information.router, dependencies=[Depends(get_current_active_user)])
router.include_router(multicamera.router, dependencies=[Depends(get_current_active_user)])
router.include_router(online_gallery.router, dependencies=[Depends(get_current_active_user)])
router.include_router(share.router, dependencies=[Depends(get_current_active_user)])
