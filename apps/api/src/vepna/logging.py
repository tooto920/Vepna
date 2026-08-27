"""Structured logging and request-context propagation.

- JSON logs in production (Loki-friendly), pretty console locally.
- Every request gets a request-id (contextvar) included in all log lines.
- PII discipline: log emitters must never receive passwords, tokens, or
  message bodies — enforced by review + dedicated tests (SECURITY §11).
"""

import contextvars
import logging
import re
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

import structlog
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")
_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def new_request_id() -> str:
    return uuid.uuid4().hex[:16]


def configure_logging(level: str = "INFO", json_output: bool = False) -> None:
    """Configure structlog for the whole process. Idempotent."""
    shared_processors: list[structlog.typing.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        # NOTE: deliberately NOT using structlog.stdlib.add_logger_name — it
        # reads ``logger.name``, which PrintLogger (our non-stdlib factory)
        # does not provide. The module name is bound explicitly in get_logger.
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        _add_request_id,
    ]

    renderer: structlog.typing.Processor
    if json_output:
        renderer = structlog.processors.JSONRenderer()
    else:
        renderer = structlog.dev.ConsoleRenderer(colors=False)

    structlog.configure(
        processors=[*shared_processors, renderer],
        wrapper_class=structlog.make_filtering_bound_logger(
            logging.getLevelNamesMapping().get(level.upper(), logging.INFO)
        ),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )


def _add_request_id(
    logger: Any, method_name: str, event_dict: structlog.typing.EventDict
) -> structlog.typing.EventDict:
    event_dict.setdefault("request_id", request_id_var.get())
    return event_dict


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """Return a structlog logger with ``logger_name`` bound explicitly.

    Binding here (instead of via the add_logger_name processor) keeps the
    pipeline compatible with the non-stdlib PrintLogger factory.
    """
    return structlog.get_logger().bind(logger_name=name)  # type: ignore[no-any-return]


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Assigns a request-id to every request; echoes it back in a header."""

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        candidate = request.headers.get("X-Request-ID", "")
        # Client correlation IDs are useful, but must not become a log/header
        # injection vector or an unbounded label. Invalid values are replaced
        # with a server-generated ID.
        rid = candidate if _REQUEST_ID_RE.fullmatch(candidate) else new_request_id()
        token = request_id_var.set(rid)
        try:
            response = await call_next(request)
        finally:
            request_id_var.reset(token)
        response.headers["X-Request-ID"] = rid
        return response
