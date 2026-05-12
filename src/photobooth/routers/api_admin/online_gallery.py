"""Admin endpoints for Online Gallery (R2 session ZIP)."""

import io
import logging
import time
import zipfile
from pathlib import Path

from fastapi import APIRouter, HTTPException

from ... import TMP_PATH
from ...appconfig import appconfig
from ...container import container

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/online-gallery", tags=["online-gallery"])


@router.post("/test-upload")
def test_upload():
    """Build a tiny test ZIP and upload to R2 to verify the configuration. The test
    object is uploaded under <prefix>/_test_<timestamp>.zip."""
    cfg = appconfig.r2
    og = appconfig.online_gallery

    if not cfg.enabled:
        raise HTTPException(status_code=400, detail="R2 belum diaktifkan di settings.")
    missing = [
        name for name, val in [
            ("account_id", cfg.account_id),
            ("access_key_id", cfg.access_key_id),
            ("secret_access_key", cfg.secret_access_key),
            ("bucket_name", cfg.bucket_name),
            ("public_base_url", cfg.public_base_url),
        ] if not val
    ]
    if missing:
        raise HTTPException(status_code=400, detail=f"Konfigurasi R2 belum lengkap: {', '.join(missing)}")

    Path(TMP_PATH).mkdir(parents=True, exist_ok=True)
    timestamp = int(time.time())
    test_path = Path(TMP_PATH) / f"_test_upload_{timestamp}.zip"

    with zipfile.ZipFile(test_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("hello.txt", "Online Gallery test upload — this file confirms R2 is reachable.")

    r2_key = f"{og.upload_path_prefix.strip('/')}/_test_{timestamp}.zip"

    try:
        public_url = container.r2_upload_service.upload_file_sync(
            test_path, r2_key, content_type="application/zip"
        )
    except Exception as exc:
        logger.exception(exc)
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    finally:
        try:
            test_path.unlink(missing_ok=True)
        except Exception:
            pass

    return {"ok": True, "url": public_url, "r2_key": r2_key}
