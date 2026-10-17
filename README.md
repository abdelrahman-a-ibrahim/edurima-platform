# Edurima

An animated, responsive coming-soon page using the original Edurima logo. The illustration is native SVG/CSS, with reduced-motion support, a pause control, and a playful interactive demo build. The blueprint describes planned features; no courses, checkout, accounts, or labs are implemented yet.

## Preview locally

No frontend build or dependencies are needed:

```sh
python3 -m http.server 8080 --directory dist
```

Open http://localhost:8080.

## Run with FastAPI

Python 3.10+ recommended. The static hosting deployment does not execute Python; this entry point is for a Python-capable host or local development.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open http://localhost:8000. Health endpoint: `/api/health`.

## Hosting and the domain

Deploy the contents of `dist/` to static hosting. If a Hostinger hosting plan supports custom HTML, these same files can go into its public web directory. Buying a domain alone does not provide hosting.

The Sites deployment is a review preview and starts private. A public launch needs public hosting access and DNS configured for both `edurima.com` and `www.edurima.com`. Use the exact A/CNAME and validation records supplied by the selected host; do not invent IP addresses. Preserve email MX/TXT records. Configure a canonical hostname redirect and confirm HTTPS on both names before announcing launch.

Hostinger DNS guide: https://www.hostinger.com/support/dns/

## Future platform

FastAPI is a suitable backend for identity integration, courses, learning tracks, purchases, workshop scheduling, and lab orchestration. Keep the frontend independently deployable. Add PostgreSQL and migrations when persistent data is needed. Validate payment webhooks and enforce course access on the backend. Provision labs asynchronously in isolated environments with resource limits and expiry.

Use a specialist video provider for transcoding, streaming, and multi-DRM rather than serving videos directly from FastAPI. Signed short-lived playback access, account/session controls, and user-specific watermarks can deter sharing, but cannot guarantee protection against all recording, especially external cameras. DRM support and capture restrictions vary by device/browser.

Start with a modular application; extract services when real scaling or isolation requirements justify it. Google Fonts are optional external requests; the page falls back to local system fonts.
