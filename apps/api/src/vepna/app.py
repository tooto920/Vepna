"""FastAPI application assembly.

Wires the existing infrastructure modules into a runnable app:
request-id logging → Prometheus metrics → global error handlers → CORS →
health/readiness/metrics endpoints → lifespan cleanup.

The current repository exposes operational endpoints, AI infrastructure and
the first identity/tenant routes. Domain features remain intentionally
incremental; non-AI endpoints never depend on AI availability.
"""

import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response

from vepna import __version__
from vepna.ai.factory import get_inference_engine, shutdown_inference_engine
from vepna.ai.limits import close_ai_limiter
from vepna.ai.service import reset_ai_tutor_service
from vepna.auth import csrf_cookie_name, session_cookie_name
from vepna.config import (
    Settings,
    get_settings,
    validate_database_url,
    validate_runtime_settings,
)
from vepna.db import check_database_connection, dispose_engine
from vepna.emailing import reset_email_provider
from vepna.errors import install_error_handlers
from vepna.logging import RequestContextMiddleware, configure_logging, get_logger
from vepna.rate_limit import close_rate_limiter
from vepna.routers import (
    admin,
    ai_tutor,
    assignments,
    auth,
    classes,
    courses,
    notifications,
    organizations,
    platform,
    platform_operations,
    platform_webauthn,
    progress,
)
from vepna.security import OriginValidationMiddleware, SecurityHeadersMiddleware
from vepna.telemetry import MetricsMiddleware, metrics_response

logger = get_logger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(level=settings.log_level, json_output=settings.log_json)
    validate_database_url(settings.database_url)
    validate_runtime_settings(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        logger.info(
            "api_starting",
            environment=settings.environment,
            ai_provider=settings.ai_provider,
        )
        yield
        reset_ai_tutor_service()
        reset_email_provider()
        await shutdown_inference_engine()
        await close_ai_limiter(settings.redis_url)
        await close_rate_limiter(settings.redis_url)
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

    # Starlette executes the last-added middleware first. Origin validation is
    # innermost so its early 403 responses still receive metrics, request IDs
    # and security headers from the outer layers.
    app.add_middleware(
        OriginValidationMiddleware,
        allowed_origins=settings.cors_origins,
        cookie_name=session_cookie_name(settings),
        csrf_cookie_name=csrf_cookie_name(settings),
    )

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PATCH", "DELETE"],
            allow_headers=["Content-Type", "X-CSRF-Token", "X-Request-ID"],
        )
    app.add_middleware(MetricsMiddleware)
    app.add_middleware(SecurityHeadersMiddleware, production=settings.is_production)
    app.add_middleware(RequestContextMiddleware)

    install_error_handlers(app)
    app.include_router(auth.router)
    app.include_router(admin.router)
    app.include_router(organizations.router)
    app.include_router(classes.router)
    app.include_router(courses.router)
    app.include_router(assignments.router)
    app.include_router(notifications.router)
    app.include_router(progress.router)
    app.include_router(platform.router)
    app.include_router(platform_operations.router)
    app.include_router(platform_webauthn.router)
    app.include_router(ai_tutor.router)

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
    async def metrics(request: Request) -> Response:
        """Prometheus scrape endpoint, concealed unless authorized in production."""
        if settings.is_production:
            configured = settings.metrics_token
            supplied = request.headers.get("authorization", "")
            if configured is None or not secrets.compare_digest(
                supplied,
                f"Bearer {configured.get_secret_value()}",
            ):
                return Response(status_code=404)
        return metrics_response()

    # Bind engine construction to startup so misconfiguration (e.g. missing key)
    # surfaces immediately with a clear operator message — except for the fake
    # provider used in tests, which is constructed lazily anyway.
    if settings.ai_enabled and settings.ai_provider != "fake":
        get_inference_engine()

    return app


app = create_app()
