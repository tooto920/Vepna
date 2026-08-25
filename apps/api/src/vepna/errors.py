"""Global error handling.



Rules (SECURITY §6): stack traces never leave the server; clients get a
generic, safe message; the full exception is logged server-side with the
request-id for correlation. No exception is ever silently swallowed.
"""

import uuid
from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from vepna.logging import get_logger

logger = get_logger(__name__)


class VepnaError(Exception):
    """Base class for domain errors that should map to a specific HTTP status."""

    status_code: int = status.HTTP_400_BAD_REQUEST
    public_message: str = "Požadavek se nezdařil."

    def __init__(self, public_message: str | None = None) -> None:
        super().__init__(public_message or self.public_message)
        if public_message:
            self.public_message = public_message


class NotFoundError(VepnaError):
    status_code = status.HTTP_404_NOT_FOUND
    public_message = "Záznam nebyl nalezen."


class ForbiddenError(VepnaError):
    status_code = status.HTTP_403_FORBIDDEN
    public_message = "Nemáte oprávnění k této akci."


class ConflictError(VepnaError):
    status_code = status.HTTP_409_CONFLICT
    public_message = "Požadavek koliduje se stávajícím stavem."


def _error_body(code: str, message: str, trace_id: str) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "trace_id": trace_id}}


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(VepnaError)
    async def handle_vepna_error(request: Request, exc: VepnaError) -> JSONResponse:
        trace_id = uuid.uuid4().hex[:12]
        logger.info(
            "domain_error",
            error_type=type(exc).__name__,
            path=request.url.path,
            trace_id=trace_id,
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_body(type(exc).__name__, exc.public_message, trace_id),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        trace_id = uuid.uuid4().hex[:12]
        logger.info(
            "validation_error",
            path=request.url.path,
            trace_id=trace_id,
            errors=exc.errors(),
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=_error_body("ValidationError", "Neplatná vstupní data.", trace_id),
        )

    @app.exception_handler(HTTPException)
    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(request: Request, exc: HTTPException) -> JSONResponse:
        # Registered for BOTH fastapi and starlette HTTPException: routing
        # errors (404/405) raise Starlette's class, whose MRO does not reach
        # the fastapi subclass — without both keys they'd bypass the envelope.
        trace_id = uuid.uuid4().hex[:12]
        logger.info(
            "http_exception",
            status_code=exc.status_code,
            path=request.url.path,
            trace_id=trace_id,
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_body("HTTPError", str(exc.detail), trace_id),
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        trace_id = uuid.uuid4().hex[:12]
        logger.error(
            "unhandled_exception",
            path=request.url.path,
            trace_id=trace_id,
            exc_info=exc,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_error_body(
                "InternalError",
                "Došlo k neočekávané chybě. Zkuste to prosím znovu.",
                trace_id,
            ),
        )
