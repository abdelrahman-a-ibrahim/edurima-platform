"""Application entry point.

``create_app`` builds the FastAPI application. Uvicorn loads it with
``uvicorn edurima.main:app`` (see the Dockerfile and docker-compose.yml).
Later tickets (#66) move configuration, routers and middleware into
``edurima.core`` and register each module's router here.
"""

from fastapi import FastAPI

from edurima import __version__


def create_app() -> FastAPI:
    """Build and return the FastAPI application.

    Using a factory (instead of a module-level app only) lets tests create
    isolated app instances with their own settings.

    Returns:
        A configured FastAPI instance.
    """
    # Create the app with metadata that shows up in the OpenAPI docs (/docs).
    app = FastAPI(
        title="Edurima API",
        version=__version__,
        description="Backend for the Edurima learning platform.",
    )

    # Root endpoint: a cheap way to check the service is up and which version runs.
    @app.get("/", tags=["meta"])
    async def root() -> dict[str, str]:
        """Return the service name, status and version."""
        return {"name": "edurima-api", "status": "ok", "version": __version__}

    return app


# Module-level instance used by uvicorn in development and production.
app = create_app()
