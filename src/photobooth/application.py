"""Application module."""

import asyncio
import logging
import signal
import sys
import threading
from contextlib import asynccontextmanager
from importlib.metadata import version
from pathlib import Path
from types import FrameType

from fastapi import FastAPI
from fastapi.exception_handlers import http_exception_handler, request_validation_exception_handler
from fastapi.exceptions import HTTPException, RequestValidationError
from fastapi.requests import Request
from fastapi.staticfiles import StaticFiles

from .container import container
from .routers import api, api_admin
from .routers.api.ar import ar_router
from .routers.api.booth import booth_router
from .routers.api.voucher import voucher_router
from .routers.api.r2 import r2_router
from .routers.media import media_router
from .routers.payment import payment_router
from .routers.static import static_router
from .routers.userdata import userdata_router
from .services import niimbot_keepalive
from .services.sse import sse_service

logger = logging.getLogger(f"{__name__}")


@asynccontextmanager
async def lifespan(_: FastAPI):
    # workaround to free resources on shutdown and prevent stalling
    # https://github.com/encode/uvicorn/issues/1579#issuecomment-1419635974

    # On Windows, ProactorEventLoop throws ConnectionResetError when an SSE
    # client disconnects. Silence it — it's harmless transport cleanup noise.
    if sys.platform == "win32":
        loop = asyncio.get_event_loop()

        def _win_exc_handler(loop, context):
            exc = context.get("exception")
            if isinstance(exc, ConnectionResetError) and "call_connection_lost" in context.get("message", ""):
                return
            loop.default_exception_handler(context)

        loop.set_exception_handler(_win_exc_handler)

    # start app
    default_sigint_handler = signal.getsignal(signal.SIGINT)

    def terminate_now(signum: int, frame: FrameType | None = None):
        logger.debug("shutting down app via signal handler")
        sse_service.request_shutdown()

        container.stop()

        if callable(default_sigint_handler):
            default_sigint_handler(signum, frame)

    if threading.current_thread() is not threading.main_thread():
        # https://github.com/encode/uvicorn/pull/871
        # Signals can only be listened to from the main thread.
        # usually only during testing, but no need in testing for this.
        logger.debug("lifecycle hook not installing signal, because current_thread not main_thread")
    else:
        logger.debug("lifecycle hook installing signal to handle app shutdown")
        signal.signal(signal.SIGINT, terminate_now)  # invoked when CTRL-C
        signal.signal(signal.SIGTERM, terminate_now)  # sent by systemd on stop

    # Background task: keep Niimbot printer awake (prevent sleep/red-light)
    niimbot_keepalive.start()

    # deliver app
    yield
    # Clean up
    await niimbot_keepalive.stop()


def _create_app() -> FastAPI:
    container.logging_service.start()

    # Run config migrations for existing installs
    from .appconfig import appconfig as _appconfig

    _appconfig.migrate()

    _app = FastAPI(
        title="Photobooth-App API",
        description="API may change any time.",
        version=version("photobooth-app"),
        contact={
            "name": "mgineer85",
            "url": "https://github.com/photobooth-app/photobooth-app",
            "email": "me@mgineer85.de",
        },
        license_info={
            "name": "MIT",
            "url": "https://github.com/photobooth-app/photobooth-app/blob/main/LICENSE.md",
        },
        docs_url="/api/doc",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        dependencies=[],
        lifespan=lifespan,
    )
    _app.include_router(api.router)
    _app.include_router(api_admin.router)
    _app.include_router(ar_router)
    _app.include_router(booth_router)
    _app.include_router(voucher_router)
    _app.include_router(r2_router)
    _app.include_router(media_router)
    _app.include_router(payment_router)
    _app.include_router(static_router)
    _app.include_router(userdata_router)

    # also for convenience serve the share file so when a local hotspot is open it works just out of the box.
    _app.mount(
        "/sharepage/", StaticFiles(directory=Path(__file__).parent.parent.resolve().joinpath("web/sharepage"), html=True), name="web_sharepage"
    )
    _app.mount(
        "/qrpage/", StaticFiles(directory=Path(__file__).parent.parent.resolve().joinpath("web/qrpage"), html=True), name="web_qrpage"
    )
    # serve the spa # this is last so it catches all if not found a match earlier.
    _app.mount("/", StaticFiles(directory=Path(__file__).parent.parent.resolve().joinpath("web/frontend"), html=True), name="web_spa")

    async def custom_http_exception_handler(request: Request, exc):
        logger.error(f"HTTPException: {request.url=} {exc=}")
        return await http_exception_handler(request, exc)

    async def validation_exception_handler(request: Request, exc):
        logger.error(f"RequestValidationError: {request.url=} {exc=}")
        return await request_validation_exception_handler(request, exc)

    _app.add_exception_handler(HTTPException, custom_http_exception_handler)
    _app.add_exception_handler(RequestValidationError, validation_exception_handler)

    return _app


app = _create_app()
