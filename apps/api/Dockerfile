# syntax=docker/dockerfile:1
# -----------------------------------------------------------------------------
# Edurima API image.
# Targets:
#   dev   - hot-reload image used by docker-compose (source is mounted)
#   prod  - minimal runtime image used in Kubernetes (default target)
# Builds for linux/arm64 (Oracle VM) and linux/amd64 (CI, other clouds).
# -----------------------------------------------------------------------------

# --- Base: Python runtime shared by every stage ------------------------------
FROM python:3.12-slim-bookworm AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy
WORKDIR /app

# --- Builder: install dependencies with uv into /app/.venv -------------------
FROM base AS builder
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /usr/local/bin/uv
# Install third-party dependencies first (cached layer while pyproject is unchanged).
COPY pyproject.toml uv.lock README.md ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project
# Then install the project itself.
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev

# --- Dev: includes dev tools; source is bind-mounted by docker-compose --------
FROM builder AS dev
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen
ENV PATH="/app/.venv/bin:$PATH"
# Dev stage only (local docker-compose); the prod stage below runs as USER 10001.
# nosemgrep: dockerfile.security.missing-user.missing-user
CMD ["uvicorn", "edurima.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]

# --- Prod: only the virtualenv and source, running as a non-root user --------
FROM base AS prod
# Apply the latest Debian security fixes: the base tag can lag behind them, and
# the CI image scan (Trivy, #61) fails on fixable HIGH/CRITICAL findings.
RUN apt-get update && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*
# Create an unprivileged user (fixed UID so Kubernetes securityContext can match it).
RUN groupadd --system --gid 10001 app && useradd --system --uid 10001 --gid app app
COPY --from=builder --chown=app:app /app/.venv /app/.venv
COPY --from=builder --chown=app:app /app/src /app/src
# Alembic config and migrations, run by the chart's pre-upgrade Job (#58).
COPY --chown=app:app alembic.ini ./
COPY --chown=app:app migrations ./migrations
ENV PATH="/app/.venv/bin:$PATH"
USER 10001
EXPOSE 8000
# Graceful shutdown: on SIGTERM uvicorn stops accepting connections and waits up
# to 20 s for in-flight requests, inside the pod's 30 s grace period (#135).
CMD ["uvicorn", "edurima.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*", "--timeout-graceful-shutdown", "20"]
