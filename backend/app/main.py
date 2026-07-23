from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.dashboard import router as dashboard_router
from app.api.routes import router
from app.core.config import Settings, get_settings
from app.core.exceptions import BotError, ConfigurationError, ExchangeError, QueueFullError, SignatureVerificationError
from app.core.logging import configure_logging
from app.services.runtime import Runtime, build_runtime

configure_logging()
logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).resolve().parent / "ui" / "static"


def create_app(settings: Settings | None = None, runtime: Runtime | None = None) -> FastAPI:
    app_settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        active_runtime = runtime or build_runtime(app_settings)
        app.state.runtime = active_runtime
        await active_runtime.start()
        try:
            yield
        finally:
            await active_runtime.shutdown()

    app = FastAPI(title="LBank Trading Bot", version="0.2.0", lifespan=lifespan)
    app.state.settings = app_settings
    app.include_router(router)
    app.include_router(dashboard_router)
    if STATIC_DIR.exists():
        app.mount("/ui/static", StaticFiles(directory=str(STATIC_DIR)), name="ui-static")
    register_exception_handlers(app)
    return app


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def _validation_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": exc.errors()})

    @app.exception_handler(SignatureVerificationError)
    async def _signature_handler(_: Request, exc: SignatureVerificationError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.exception_handler(QueueFullError)
    async def _queue_full_handler(_: Request, exc: QueueFullError) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    @app.exception_handler(ConfigurationError)
    async def _config_handler(_: Request, exc: ConfigurationError) -> JSONResponse:
        return JSONResponse(status_code=500, content={"detail": str(exc)})

    @app.exception_handler(ExchangeError)
    async def _exchange_handler(_: Request, exc: ExchangeError) -> JSONResponse:
        return JSONResponse(status_code=502, content={"detail": str(exc)})

    @app.exception_handler(BotError)
    async def _bot_handler(_: Request, exc: BotError) -> JSONResponse:
        return JSONResponse(status_code=500, content={"detail": str(exc)})


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=False)
