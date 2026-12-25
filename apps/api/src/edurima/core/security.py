"""HTTP security middleware: origin allow-list and security response headers (#121).

``OriginGuardMiddleware``
    CORS only stops a browser from *reading* a cross-origin response; the
    request itself still reaches the API. This guard rejects, with ``403``,
    any request whose ``Origin`` header is not on the allow-list
    (``CORS_ORIGINS``), so a foreign site can't trigger side effects even with
    simple (non-preflighted) requests. Requests without ``Origin`` (servers,
    webhooks, top-level navigations, the web app's server-side calls) pass;
    they carry no ambient browser credentials from another site.

``SecurityHeadersMiddleware``
    Adds hardening headers to every response: no MIME sniffing, no framing, no
    referrer, a locked-down Content-Security-Policy for JSON responses, cross-
    origin isolation hints, HSTS when cookies are ``Secure`` (that is, behind
    HTTPS), and ``Cache-Control: no-store`` unless the endpoint set its own.
    An endpoint that sends its own Content-Security-Policy (game files, #406)
    also decides there who may frame it.

Both are pure ASGI middleware (no ``BaseHTTPMiddleware``) so they add almost
no overhead and work with streaming responses.
"""

import json

from starlette.types import ASGIApp, Message, Receive, Scope, Send

# Paths that serve the interactive API docs (HTML that loads its own scripts).
# They exist only outside production and get no restrictive CSP.
DOCS_PATHS = ("/docs", "/redoc")

# Locked-down policy for JSON: nothing may load, nothing may frame the API.
API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"

# Two years, the HSTS preload minimum.
HSTS = "max-age=63072000; includeSubDomains"


class OriginGuardMiddleware:
    """Reject browser requests coming from origins that are not allowed."""

    def __init__(self, app: ASGIApp, allowed_origins: list[str]) -> None:
        """Wrap ``app``; ``allowed_origins`` is the exact CORS allow-list."""
        self.app = app
        self.allowed = {origin.rstrip("/").lower() for origin in allowed_origins}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Process one ASGI event."""
        # Only HTTP requests carry an Origin header worth checking.
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # No Origin, or an allowed one: let the request through. Preflights
        # (OPTIONS) are answered by the CORS middleware, which already refuses
        # unknown origins.
        headers = dict(scope.get("headers") or [])
        origin = headers.get(b"origin")
        if (
            origin is None
            or scope["method"] == "OPTIONS"
            or origin.decode("latin-1").rstrip("/").lower() in self.allowed
        ):
            await self.app(scope, receive, send)
            return

        # Unknown origin (including "null" from sandboxed frames): problem+json 403.
        request_id = scope.get("state", {}).get("request_id")
        body = json.dumps(
            {
                "type": "about:blank",
                "title": "Forbidden",
                "status": 403,
                "code": "origin_not_allowed",
                "detail": "Requests from this origin are not allowed.",
                "request_id": request_id,
            }
        ).encode()
        await send(
            {
                "type": "http.response.start",
                "status": 403,
                "headers": [
                    (b"content-type", b"application/problem+json"),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})


class SecurityHeadersMiddleware:
    """Add security headers to every HTTP response."""

    def __init__(self, app: ASGIApp, *, hsts: bool) -> None:
        """Wrap ``app``; ``hsts`` turns on Strict-Transport-Security (HTTPS only)."""
        self.app = app
        self.hsts = hsts

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Process one ASGI event."""
        # Lifespan and websocket events have no response headers to set.
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # The docs pages need their own scripts and styles: skip the strict CSP there.
        path: str = scope.get("path", "")
        is_docs = path.startswith(DOCS_PATHS)

        # Add the headers once, on the response start message.
        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers: list[tuple[bytes, bytes]] = message.setdefault("headers", [])
                present = {name.lower() for name, _ in headers}

                # Always-on hardening headers.
                headers.extend(
                    [
                        (b"x-content-type-options", b"nosniff"),
                        (b"referrer-policy", b"no-referrer"),
                        (b"cross-origin-opener-policy", b"same-origin"),
                        (b"cross-origin-resource-policy", b"same-site"),
                        (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
                    ]
                )
                # Strict CSP for API responses (not for the docs HTML). A game file has
                # its own policy, whose frame-ancestors replaces X-Frame-Options.
                if b"content-security-policy" not in present:
                    headers.append((b"x-frame-options", b"DENY"))
                    if not is_docs:
                        headers.append((b"content-security-policy", API_CSP.encode()))
                # HSTS only when served over HTTPS (Secure cookies mean HTTPS).
                if self.hsts:
                    headers.append((b"strict-transport-security", HSTS.encode()))
                # Responses may carry personal data: don't let caches keep them,
                # unless the endpoint chose its own caching on purpose.
                if b"cache-control" not in present:
                    headers.append((b"cache-control", b"no-store"))
            await send(message)

        await self.app(scope, receive, send_with_headers)
