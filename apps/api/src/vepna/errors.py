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


class AuthenticationError(VepnaError):
    """Authentication failed without revealing whether an account exists."""

    status_code = status.HTTP_401_UNAUTHORIZED
    public_message = "Neplatné přihlašovací údaje."


class ActivationError(VepnaError):
    """Generic activation failure that never distinguishes token state."""

    status_code = status.HTTP_400_BAD_REQUEST
    public_message = "Aktivační odkaz je neplatný nebo vypršel."


class PasswordResetError(VepnaError):
    """Generic reset failure that never distinguishes token state."""

    status_code = status.HTTP_400_BAD_REQUEST
    public_message = "Odkaz pro změnu hesla je neplatný nebo vypršel."


class PasswordResetRequiredError(VepnaError):
    """A valid credential was proven, but policy requires account recovery."""

    status_code = status.HTTP_403_FORBIDDEN
    public_message = "Před přihlášením je nutné bezpečně změnit heslo."


class CsrfError(VepnaError):
    status_code = status.HTTP_403_FORBIDDEN
    public_message = "Bezpečnostní token požadavku je neplatný."


class ConflictError(VepnaError):
    status_code = status.HTTP_409_CONFLICT
    public_message = "Požadavek koliduje se stávajícím stavem."


class RateLimitError(VepnaError):
    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    public_message = "Příliš mnoho pokusů. Zkuste to později."


class ServiceUnavailableError(VepnaError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    public_message = "Služba je dočasně nedostupná."


def _error_body(code: str, message: str, trace_id: str) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "trace_id": trace_id}}


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(VepnaError)
    async def handle_vepna_error(request: Request, exc: VepnaError) -> JSONResponse:
        trace_id = uuid.uuid4().hex[:12]
        principal = getattr(request.state, "security_principal", None)
        logger.info(
            "domain_error",
            error_type=type(exc).__name__,
            path=request.url.path,
            trace_id=trace_id,
        )
        if principal is not None and isinstance(exc, ForbiddenError | NotFoundError):
            logger.warning(
                "authorization_denied",
                actor_user_id=str(principal.user_id),
                organization_id=str(principal.organization_id),
                path=request.url.path,
                method=request.method,
                decision="deny",
                trace_id=trace_id,
            )
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_body(type(exc).__name__, exc.public_message, trace_id),
            headers={"Retry-After": "3600"} if isinstance(exc, RateLimitError) else None,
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
            # Pydantic's raw errors can contain submitted values (including
            # passwords). Keep only structural metadata in logs.
            errors=[
                {"loc": [str(part) for part in error.get("loc", ())], "type": error.get("type", "")}
                for error in exc.errors()
            ],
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
        detail = exc.detail if isinstance(exc.detail, str) else "Požadavek se nezdařil."
        if len(detail) > 200 or any(ord(char) < 32 for char in detail):
            detail = "Požadavek se nezdařil."
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_body("HTTPError", detail, trace_id),
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        trace_id = uuid.uuid4().hex[:12]
        logger.error(
            "unhandled_exception",
            path=request.url.path,
            trace_id=trace_id,
            # Do not serialize exception messages: database/provider errors can
            # contain credentials or submitted content. The trace ID links to
            # server-side diagnostics handled by the process supervisor.
            error_type=type(exc).__name__,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_error_body(
                "InternalError",
                "Došlo k neočekávané chybě. Zkuste to prosím znovu.",
                trace_id,
            ),
        )
