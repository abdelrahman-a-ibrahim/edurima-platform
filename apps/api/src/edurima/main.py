"""Application entry point.

``create_app`` assembles the FastAPI application from ``edurima.core`` pieces:
settings, logging, database, middleware, error handlers, health and metrics,
then registers each business module's router. Uvicorn loads ``edurima.main:app``.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from edurima import __version__
from edurima.core.cache.port import ResilientStore, create_store
from edurima.core.config import Settings, get_settings
from edurima.core.db.session import create_database
from edurima.core.errors import register_error_handlers
from edurima.core.health import router as health_router
from edurima.core.logging import configure_logging
from edurima.core.middleware import RequestContextMiddleware
from edurima.core.observability import (
    MetricsMiddleware,
    configure_tracing,
    metrics_response,
    start_metrics_server,
)
from edurima.core.security import OriginGuardMiddleware, SecurityHeadersMiddleware
from edurima.core.storage import create_storage
from edurima.handlers import register_privacy_modules
from edurima.models import import_all_models
from edurima.modules.admin.people_router import router as people_router
from edurima.modules.admin.places import router as places_router
from edurima.modules.admin.router import router as admin_router
from edurima.modules.auth.router import router as auth_router
from edurima.modules.billing.cancel_router import router as cancel_router
from edurima.modules.billing.router import router as billing_router
from edurima.modules.billing.sales_router import router as sales_router
from edurima.modules.billing.transfers_router import router as transfers_router
from edurima.modules.billing.webhook_router import router as payment_webhooks_router
from edurima.modules.catalog.router import router as series_admin_router
from edurima.modules.certificates.router import router as certificates_router
from edurima.modules.cohorts.admin_router import router as cohorts_admin_router
from edurima.modules.cohorts.calendar_router import router as calendar_router
from edurima.modules.cohorts.feedback_router import router as feedback_router
from edurima.modules.cohorts.files_router import router as session_files_router
from edurima.modules.cohorts.launches_router import router as launches_router
from edurima.modules.cohorts.messages_router import router as group_messages_router
from edurima.modules.cohorts.router import router as catalog_router
from edurima.modules.cohorts.series_router import my_router as my_series_router
from edurima.modules.cohorts.series_router import router as series_router
from edurima.modules.cohorts.student_router import router as live_router
from edurima.modules.cohorts.webhook_router import router as jitsi_events_router
from edurima.modules.cohorts.young_router import admin_router as young_admin_router
from edurima.modules.cohorts.young_router import router as young_router
from edurima.modules.community.router import router as community_router
from edurima.modules.exercises.admin_router import router as exercises_admin_router
from edurima.modules.exercises.instructor_router import router as teaching_router
from edurima.modules.exercises.router import router as exercises_router
from edurima.modules.family.router import router as family_router
from edurima.modules.games.router import router as games_router
from edurima.modules.homework.router import router as homework_router
from edurima.modules.homework.staff_router import router as homework_staff_router
from edurima.modules.instructors.joining_router import router as joining_router
from edurima.modules.instructors.router import router as instructors_router
from edurima.modules.leads.router import router as leads_router
from edurima.modules.learning.admin_router import router as enrollments_admin_router
from edurima.modules.learning.attachments_router import router as attachments_router
from edurima.modules.learning.catalog_router import router as recorded_catalog_router
from edurima.modules.learning.lessons_router import router as lessons_router
from edurima.modules.learning.router import router as my_courses_router
from edurima.modules.media.router import router as videos_router
from edurima.modules.notifications.admin_router import router as team_inbox_router
from edurima.modules.notifications.sent_router import router as sent_emails_router
from edurima.modules.organisations.admin_router import router as organisations_admin_router
from edurima.modules.organisations.projects_router import router as organisations_projects_router
from edurima.modules.organisations.router import router as organisations_router
from edurima.modules.points.router import router as points_router
from edurima.modules.protection.router import router as protection_router
from edurima.modules.reports.router import router as reports_router
from edurima.modules.reviews.router import router as reviews_router


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build and return the FastAPI application.

    Args:
        settings: Settings to use; defaults to values from the environment.
            Tests pass their own settings to get isolated app instances.

    Returns:
        A fully configured FastAPI instance.
    """
    settings = settings or get_settings()
    configure_logging(settings.log_level, pretty=settings.log_pretty)
    # Load every model so cross-module foreign keys resolve before the first query.
    import_all_models()

    # Lifespan: create the database pools, the key-value store and (when
    # METRICS_PORT is set) the internal metrics listener on startup; close
    # them on shutdown.
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.db = create_database(settings)
        app.state.store = create_store(settings)
        stop_metrics = None
        if settings.metrics_port:
            stop_metrics = start_metrics_server(settings.metrics_port)
        try:
            yield
        finally:
            if stop_metrics:
                stop_metrics()
            await app.state.db.dispose()
            if isinstance(app.state.store, ResilientStore):
                await app.state.store.close()

    app = FastAPI(
        title="Edurima API",
        version=__version__,
        description="Backend for the Edurima learning platform.",
        lifespan=lifespan,
        # Interactive docs and the schema are for development; production hides them (#121).
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None if settings.is_production else "/redoc",
        openapi_url=None if settings.is_production else "/openapi.json",
    )
    app.state.settings = settings
    # Object storage (S3 API, or memory in tests). Presigning needs no network,
    # so the client is built once here, not per request.
    app.state.storage = create_storage(settings)

    # CORS: only the web app's own origins may call the API with cookies (#121).
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-CSRF-Token", "Idempotency-Key", "Authorization"],
        # Content-Disposition: the data export download keeps its file name (#159).
        expose_headers=["X-Request-ID", "Retry-After", "Content-Disposition"],
        max_age=600,
    )

    # Origin guard: refuse requests from any browser origin outside the allow-list,
    # so foreign sites can't cause side effects even when CORS hides the response (#121).
    app.add_middleware(OriginGuardMiddleware, allowed_origins=settings.cors_origins)

    # Security headers on every response, including errors from the guard (#121).
    app.add_middleware(SecurityHeadersMiddleware, hsts=settings.cookie_secure)

    # Middleware (the last added runs first): metrics wrap everything, then request context.
    app.add_middleware(RequestContextMiddleware, default_tenant_id=settings.default_tenant_id)
    app.add_middleware(MetricsMiddleware)

    # Consistent problem+json errors.
    register_error_handlers(app)

    # Each module's personal-data export and erasure hooks (#159).
    register_privacy_modules()

    # Root status endpoint: service name and version.
    @app.get("/", tags=["meta"])
    async def root() -> dict[str, str]:
        """Return the service name, status and version."""
        return {"name": "edurima-api", "status": "ok", "version": __version__}

    # Operational endpoints: probes, and Prometheus scraping on the main port
    # only when no internal metrics port is configured (#116).
    app.include_router(health_router)
    if not settings.metrics_port:
        app.add_route("/metrics", metrics_response, include_in_schema=False)

    # Business module routers (each module exposes one router).
    app.include_router(auth_router)
    app.include_router(catalog_router)
    app.include_router(recorded_catalog_router)
    app.include_router(series_router)
    app.include_router(my_series_router)
    app.include_router(young_router)
    app.include_router(young_admin_router)
    app.include_router(billing_router)
    app.include_router(payment_webhooks_router)
    app.include_router(live_router)
    app.include_router(jitsi_events_router)
    app.include_router(cohorts_admin_router)
    app.include_router(launches_router)
    app.include_router(session_files_router)
    app.include_router(calendar_router)
    app.include_router(feedback_router)
    app.include_router(group_messages_router)
    app.include_router(certificates_router)
    app.include_router(series_admin_router)
    app.include_router(enrollments_admin_router)
    app.include_router(exercises_router)
    app.include_router(exercises_admin_router)
    app.include_router(teaching_router)
    app.include_router(homework_router)
    app.include_router(homework_staff_router)
    app.include_router(games_router)
    app.include_router(family_router)
    app.include_router(instructors_router)
    app.include_router(joining_router)
    app.include_router(leads_router)
    app.include_router(videos_router)
    app.include_router(lessons_router)
    app.include_router(my_courses_router)
    app.include_router(attachments_router)
    app.include_router(team_inbox_router)
    app.include_router(sent_emails_router)
    app.include_router(transfers_router)
    app.include_router(organisations_admin_router)
    app.include_router(organisations_projects_router)
    app.include_router(organisations_router)
    app.include_router(points_router)
    app.include_router(reports_router)
    app.include_router(reviews_router)
    app.include_router(protection_router)
    app.include_router(community_router)
    app.include_router(admin_router)
    app.include_router(people_router)
    app.include_router(cancel_router)
    app.include_router(sales_router)
    app.include_router(places_router)

    # Tracing is enabled only when an OTLP endpoint is configured.
    configure_tracing(app, settings)
    return app


# Module-level instance used by uvicorn in development and production.
app = create_app()
