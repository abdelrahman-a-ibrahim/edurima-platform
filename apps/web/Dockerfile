# syntax=docker/dockerfile:1
# -----------------------------------------------------------------------------
# Edurima web image (Next.js standalone server).
# Build context: the REPOSITORY ROOT (pnpm workspace), e.g.
#   docker build -f apps/web/Dockerfile .
# Targets:
#   dev   - next dev with hot reload (source mounted by docker-compose)
#   prod  - minimal standalone server, non-root (default target)
# -----------------------------------------------------------------------------

# --- Base: Node with pnpm via corepack-free install ---------------------------
FROM node:22-bookworm-slim AS base
ENV PNPM_HOME=/pnpm PATH=/pnpm:$PATH NEXT_TELEMETRY_DISABLED=1
RUN npm install -g pnpm@12 && pnpm --version
WORKDIR /repo

# --- Deps: install workspace dependencies (cached while lockfile is unchanged) -
FROM base AS deps
COPY pnpm-workspace.yaml pnpm-lock.yaml package.json ./
COPY apps/web/package.json apps/web/
RUN --mount=type=cache,target=/pnpm/store pnpm install --frozen-lockfile --filter @edurima/web

# --- Dev: next dev; source is bind-mounted ------------------------------------
FROM deps AS dev
WORKDIR /repo/apps/web
# Dev stage only (local docker-compose); the prod stage below runs as a non-root user.
# nosemgrep: dockerfile.security.missing-user.missing-user
CMD ["pnpm", "dev", "--hostname", "0.0.0.0"]

# --- Builder: produce the standalone production bundle ------------------------
FROM deps AS builder
COPY apps/web apps/web
RUN pnpm --filter @edurima/web build

# --- Prod: only the standalone output, running as a non-root user -------------
FROM node:22-bookworm-slim AS prod
# Apply the latest Debian security fixes: the base tag can lag behind them, and
# the CI image scan (Trivy, #61) fails on fixable HIGH/CRITICAL findings.
RUN apt-get update && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*
# The server needs only `node`. Remove the bundled npm, npx and corepack: they
# are never run in production and carry their own vulnerable dependencies.
RUN rm -rf /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/corepack \
    /usr/local/bin/npm /usr/local/bin/npx /usr/local/bin/corepack
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
WORKDIR /app
RUN groupadd --system --gid 10001 app && useradd --system --uid 10001 --gid app app
# Standalone server, static assets and public files.
COPY --from=builder --chown=app:app /repo/apps/web/.next/standalone ./
COPY --from=builder --chown=app:app /repo/apps/web/.next/static ./apps/web/.next/static
COPY --from=builder --chown=app:app /repo/apps/web/public ./apps/web/public
USER 10001
EXPOSE 3000
CMD ["node", "apps/web/server.js"]
