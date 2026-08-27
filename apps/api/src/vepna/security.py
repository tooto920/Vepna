"""Small, framework-independent HTTP hardening middleware."""

from collections.abc import Iterable
from typing import ClassVar

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class SecurityHeadersMiddleware:
    """Add safe defaults to every API response.

    TLS termination normally happens at Caddy, so HSTS is enabled only for the
    production environment by the application factory.
    """

    def __init__(self, app: ASGIApp, *, production: bool = False) -> None:
        self.app = app
        self.production = production

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message.get("type") == "http.response.start":
                headers = list(message.get("headers", []))
                names = {name.lower() for name, _ in headers}
                defaults = (
                    (b"x-content-type-options", b"nosniff"),
                    (b"referrer-policy", b"strict-origin-when-cross-origin"),
                    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
                    (b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'"),
                )
                headers.extend((name, value) for name, value in defaults if name not in names)
                if self.production and b"strict-transport-security" not in names:
                    headers.append(
                        (b"strict-transport-security", b"max-age=31536000; includeSubDomains")
                    )
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_with_headers)


class OriginValidationMiddleware:
    """Reject cross-site state changes when a session cookie is present.

    SameSite=Lax remains the primary browser control. This explicit Origin
    check protects cookie-authenticated JSON mutations from a compromised or
    misconfigured client and keeps command-line clients working when they do
    not send an Origin header. A future CSRF token can be layered on without
    changing route handlers.
    """

    _UNSAFE_METHODS: ClassVar[frozenset[bytes]] = frozenset({b"POST", b"PUT", b"PATCH", b"DELETE"})

    def __init__(self, app: ASGIApp, *, allowed_origins: Iterable[str], cookie_name: str) -> None:
        self.app = app
        self.allowed_origins = frozenset(allowed_origins)
        self.cookie_name = cookie_name.encode("latin-1")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope.get("type") != "http"
            or scope.get("method", "GET").encode() not in self._UNSAFE_METHODS
        ):
            await self.app(scope, receive, send)
            return

        headers = {name.lower(): value for name, value in scope.get("headers", [])}
        cookie_header = headers.get(b"cookie", b"")
        has_session_cookie = any(
            part.strip().startswith(self.cookie_name + b"=") for part in cookie_header.split(b";")
        )
        origin = headers.get(b"origin")
        if has_session_cookie and origin is not None:
            try:
                origin_text = origin.decode("latin-1")
            except UnicodeDecodeError:
                origin_text = ""
            if origin_text not in self.allowed_origins:
                return await JSONResponse(
                    status_code=403,
                    content={
                        "error": {
                            "code": "CSRFOriginError",
                            "message": "Požadavek z tohoto zdroje není povolen.",
                        }
                    },
                )(scope, receive, send)
        await self.app(scope, receive, send)
