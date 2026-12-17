# ADR 0002: Nonce-based CSP with per-request page rendering

- **Status:** accepted
- **Date:** 2026-12-17

## Context
The web app must ship a strict Content-Security-Policy, with no `unsafe-inline` scripts, to meet OWASP ASVS L2 (#120). Next.js lets only our own scripts run by stamping a per-request nonce on them. A page shell prerendered at build time (Cache Components / partial prerendering) has no request, so it has no nonce. In a production build with PPR on, the browser blocked about 14 scripts per page. Next.js documents nonces and PPR as incompatible.

## Decision
- `src/proxy.ts` creates a fresh nonce for every page request and sends a strict CSP: nonce plus `'strict-dynamic'` for scripts, `frame-ancestors 'none'`, and only the API and Jitsi as outside hosts.
- Cache Components and partial prerendering are turned off. The root layout calls `connection()`, so every page renders per request.
- Static security headers (HSTS, `nosniff`, frame denial, referrer and permissions policies) are set in `next.config.ts`.

## Alternatives considered
- **CSP with `'unsafe-inline'` scripts, keeping PPR:** fast static shells, but an injected inline script would run, which defeats the main purpose of a CSP.
- **Hash-based CSP (experimental SRI):** covers the external chunks only. Next's inline flight-data scripts change with every page, so they can't be hashed in advance. The feature is also experimental.

## Consequences
- More server work per page view, because the shell is no longer prebuilt. API data was already fetched per request and the app had no `"use cache"`, so the cost is the shell render only. The web pods are stateless and scale with the HPA.
- Pages can't be cached at the CDN as HTML. Static assets (`/_next/static`) still are.
- If Next.js adds nonce support for prerendered shells, we can re-enable Cache Components.
