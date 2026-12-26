"""Metrics (Prometheus) and tracing (OpenTelemetry).

- ``MetricsMiddleware`` records request count and latency per route template
  (``/cohorts/{slug}``, not the raw path, so cardinality stays bounded).
- ``metrics_response`` renders the Prometheus exposition format for ``/metrics``.
- ``start_metrics_server`` serves the same metrics on a separate internal port
  (``METRICS_PORT``), so the public listener never exposes them.
- ``configure_tracing`` enables OTLP tracing only when an endpoint is configured,
  so any OpenTelemetry-compatible backend (self-hosted or cloud) can be used.
"""

import time
from collections.abc import Callable

from fastapi import FastAPI
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    Counter,
    Histogram,
    generate_latest,
    start_http_server,
)
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from edurima.core.config import Settings

# RED metrics: Rate and Errors (counter by status), Duration (histogram).
REQUESTS = Counter("http_requests_total", "HTTP requests handled", ["method", "route", "status"])
LATENCY = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency",
    ["method", "route"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
)

# Reliability signal: Valkey calls that failed and fell back (#297). The API
# keeps serving on a fallback, so this counter is how an outage is noticed.
CACHE_ERRORS = Counter(
    "edurima_cache_errors_total",
    "Key-value store calls that failed and used the in-process fallback",
    ["operation"],
)

# Security signal: student logins that look like a shared account (#168).
SHARING_ALERTS = Counter(
    "auth_account_sharing_suspected_total",
    "Student logins whose last 24h of sessions span too many IP addresses or countries",
)


# Security signals behind the alerts of #154. The label values are created here,
# at zero: Prometheus cannot see the first increase of a series that did not
# exist before, so the first attack would otherwise be missed.
LOGIN_FAILURES = Counter(
    "auth_login_failures_total",
    "Sign-ins refused for a wrong email or password, or a wrong second-factor code",
    ["step"],
)
for _step in ("password", "mfa"):
    LOGIN_FAILURES.labels(_step)

WEBHOOK_REJECTIONS = Counter(
    "webhook_rejected_total",
    "Webhook calls refused because their secret or signature was missing or wrong",
    ["source"],
)
for _source in ("jitsi", "paymob"):
    WEBHOOK_REJECTIONS.labels(_source)

STAFF_NEW_LOCATIONS = Counter(
    "auth_staff_new_location_total",
    "Admin or instructor sign-ins from a country that account had not used before",
)


def _route_template(scope: Scope) -> str:
    """Return the matched route's path template, or "unmatched" (keeps labels bounded).

    FastAPI stores the matched route in ``scope["route"]`` while routing, so this
    is read after the request has been handled.
    """
    route = scope.get("route")
    return str(getattr(route, "path_format", None) or getattr(route, "path", None) or "unmatched")


class MetricsMiddleware:
    """Record Prometheus request metrics for every HTTP request."""

    def __init__(self, app: ASGIApp) -> None:
        """Wrap the ASGI ``app``."""
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Time the request and record count and duration."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method = scope["method"]
        status_code = 500  # assume failure until the response starts
        start = time.perf_counter()

        # Capture the status code when the response starts.
        async def capture(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, capture)
        finally:
            # The route template is known only after routing has run.
            route = _route_template(scope)
            LATENCY.labels(method, route).observe(time.perf_counter() - start)
            REQUESTS.labels(method, route, str(status_code)).inc()


async def metrics_response(_: Request) -> Response:
    """Serve all registered metrics in the Prometheus text format."""
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


def start_metrics_server(port: int) -> Callable[[], None]:
    """Serve ``/metrics`` on ``port`` in a background thread.

    Args:
        port: TCP port of the internal listener (all interfaces, so the
            Prometheus pod can reach it; the Service and NetworkPolicy limit who).

    Returns:
        A function that stops the listener (called on app shutdown).
    """
    server, thread = start_http_server(port)

    def stop() -> None:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

    return stop


def configure_tracing(app: FastAPI, settings: Settings) -> None:
    """Enable OpenTelemetry tracing when ``OTEL_EXPORTER_OTLP_ENDPOINT`` is set.

    Args:
        app: The FastAPI app to instrument.
        settings: Settings providing the endpoint and service name.
    """
    # No endpoint configured: tracing stays off (zero overhead, no collector needed).
    if not settings.otel_exporter_otlp_endpoint:
        return

    # Imported lazily so the OTel SDK is only loaded when tracing is enabled.
    from opentelemetry import trace
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    # Describe this service so traces are grouped correctly in the backend.
    provider = TracerProvider(
        resource=Resource.create(
            {"service.name": settings.service_name, "deployment.environment": settings.edurima_env}
        )
    )
    # Export spans in batches over OTLP/HTTP.
    provider.add_span_processor(
        BatchSpanProcessor(
            OTLPSpanExporter(endpoint=f"{settings.otel_exporter_otlp_endpoint}/v1/traces")
        )
    )
    trace.set_tracer_provider(provider)
    # /calendar/: the address itself is the secret (#457).
    FastAPIInstrumentor.instrument_app(app, excluded_urls="healthz,readyz,metrics,/calendar/")
