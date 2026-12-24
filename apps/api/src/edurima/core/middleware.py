"""HTTP middleware applied to every request.

``RequestContextMiddleware``:
1. Assigns a request ID (reuses a valid incoming ``X-Request-ID`` from the edge,
   otherwise generates one) and returns it in the response header.
2. Binds the request ID and tenant to the logging context and the tenant
   context variable, and clears them afterwards.

Implemented as pure ASGI middleware (not BaseHTTPMiddleware) so it adds almost
no overhead and works with streaming responses.
"""

import re
from uuid import UUID

import structlog
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from edurima.core.ids import new_id
from edurima.core.tenancy import reset_current_tenant, set_current_tenant
from edurima.core.tenants.resolver import TenantResolver

# Accept only safe, reasonably short request IDs from clients/proxies.
_VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{8,128}$")


class RequestContextMiddleware:
    """Attach request ID and tenant context to every HTTP request."""

    def __init__(self, app: ASGIApp, default_tenant_id: UUID) -> None:
        """Wrap ``app``; ``default_tenant_id`` answers for hosts no tenant has claimed."""
        self.app = app
        self.tenants = TenantResolver(default_tenant_id)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Process one ASGI event."""
        # Only HTTP requests carry request context (skip lifespan/websocket events here).
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Reuse a trusted incoming request ID or generate a new one.
        headers = dict(scope.get("headers") or [])
        incoming = headers.get(b"x-request-id", b"").decode("latin-1")
        request_id = incoming if _VALID_REQUEST_ID.match(incoming) else str(new_id())
        scope.setdefault("state", {})["request_id"] = request_id

        # The academy this host name belongs to (#37).
        host = headers.get(b"host", b"").decode("latin-1")
        tenant_id = await self.tenants.resolve(scope["app"].state.db, host)

        # Bind context for logs and repositories for the duration of the request.
        structlog.contextvars.bind_contextvars(request_id=request_id, tenant_id=str(tenant_id))
        token = set_current_tenant(tenant_id)

        # Add the request ID to the response headers.
        async def send_with_request_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                message.setdefault("headers", []).append((b"x-request-id", request_id.encode()))
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            # Always clear context so it never leaks into the next request on this worker.
            reset_current_tenant(token)
            structlog.contextvars.clear_contextvars()
