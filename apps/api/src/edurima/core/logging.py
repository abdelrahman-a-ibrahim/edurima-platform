"""Structured logging.

Logs are JSON lines (one event per line) so Loki and any cloud log service can
index them. Request-scoped fields (request ID, tenant, user) are attached via
structlog's context variables by the middleware in ``core.middleware``.
"""

import logging
import re
import sys

import structlog

# The rest of these addresses is a secret: whoever has it can read a timetable (#457).
_SECRET_PATH = re.compile(r"(/calendar/)[^\s?]+")


class HideSecretPaths(logging.Filter):
    """Takes private addresses out of uvicorn's access log."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Rewrite the request's path; the line itself stays."""
        if isinstance(record.args, tuple):
            record.args = tuple(
                _SECRET_PATH.sub(r"\1***", x) if isinstance(x, str) else x for x in record.args
            )
        return True


def configure_logging(level: str = "INFO", pretty: bool = False) -> None:
    """Configure structlog and the standard library logging bridge.

    Args:
        level: Minimum log level name, e.g. ``"INFO"``.
        pretty: Render coloured, human-readable logs instead of JSON (local only).
    """
    # Processors shared by structlog and stdlib loggers (uvicorn, sqlalchemy).
    shared: list[structlog.types.Processor] = [
        structlog.contextvars.merge_contextvars,  # request_id, tenant_id, user_id
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]
    renderer: structlog.types.Processor = (
        structlog.dev.ConsoleRenderer() if pretty else structlog.processors.JSONRenderer()
    )

    # Configure structlog loggers (used by our code via structlog.get_logger()).
    structlog.configure(
        processors=[*shared, structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    # Route stdlib logging (uvicorn, libraries) through the same renderer.
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        structlog.stdlib.ProcessorFormatter(foreign_pre_chain=shared, processor=renderer)
    )
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level.upper())
    access = logging.getLogger("uvicorn.access")
    # Once, however often this runs (every app of the tests configures logging).
    if not any(isinstance(f, HideSecretPaths) for f in access.filters):
        access.addFilter(HideSecretPaths())


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    """Return a structured logger, optionally named after the calling module."""
    logger: structlog.stdlib.BoundLogger = structlog.get_logger(name)
    return logger
