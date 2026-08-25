"""FastAPI application assembly.

Wires the existing infrastructure modules into a runnable app:
request-id logging → Prometheus metrics → global error handlers → CORS →
health/readiness/metrics endpoints → lifespan cleanup.

ROADMAP Phase 0 exit: ``make dev`` boots; fresh DB migrates; CI green.
Non-AI endpoints never depend on AI availability (graceful degradation).
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response

from vepna import __version__
from vepna.ai.factory import get_inference_engine, shutdown_inference_engine
from vepna.config import Settings, get_settings, validate_database_url
from vepna.db import check_database_connection, dispose_engine
from vepna.errors import install_error_handlers
from vepna.logging import RequestContextMiddleware, configure_logging, get_logger
from vepna.telemetry import MetricsMiddleware, metrics_response

logger = get_logger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(level=settings.log_level, json_output=settings.log_json)
    validate_database_url(settings.database_url)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        logger.info(
            "api_starting",
            environment=settings.environment,
            ai_provider=settings.ai_provider,
        )
        yield
        await shutdown_inference_engine()
        await dispose_engine()
        logger.info("api_stopped")

    app = FastAPI(
        title="Vepna API",
        version=__version__,
        lifespan=lifespan,
        # Interactive docs are a dev/staging convenience only.
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None,
        openapi_url=None if settings.is_production else "/openapi.json",
    )

    # Middleware order: later-added runs first (outermost). Request context must
    # wrap everything so metrics/error logs carry the request id.
    app.add_middleware(MetricsMiddleware)
    app.add_middleware(RequestContextMiddleware)

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PATCH", "DELETE"],
            allow_headers=["Content-Type", "X-CSRF-Token", "X-Request-ID"],
        )

    install_error_handlers(app)

    @app.get("/healthz", tags=["ops"])
    async def healthz() -> dict[str, str]:
        """Liveness: process is up. No dependency checks — always cheap."""
        return {"status": "ok"}

    @app.get("/readyz", tags=["ops"])
    async def readyz() -> JSONResponse:
        """Readiness: dependencies reachable. AI is deliberately NOT probed —
        an unavailable provider must never mark the API unready."""
        database_ok = await check_database_connection()
        if not database_ok:
            return JSONResponse(status_code=503, content={"status": "degraded", "database": False})
        return JSONResponse(content={"status": "ok", "database": True})

    @app.get("/metrics", tags=["ops"])
    async def metrics() -> Response:
        """Prometheus scrape endpoint."""
        return metrics_response()

    # Bind engine construction to startup so misconfiguration (e.g. missing key)
    # surfaces immediately with a clear operator message — except for the fake
    # provider used in tests, which is constructed lazily anyway.
    if settings.ai_provider != "fake":
        get_inference_engine()

    return app


app = create_app()
