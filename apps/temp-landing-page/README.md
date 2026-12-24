> **TEMPORARY. This is the coming-soon landing page for edurima.com.**
> It stays live only until the platform's own public pages (`apps/web`) launch. Then this folder is deleted.
> - Deployed as static files from `dist/` through OpenAI Sites (see `.openai/hosting.json` and `hosting/README.md`). It is not part of the platform CI/CD.
> - DNS for edurima.com is at Hostinger. Planned move to Cloudflare: see the DNS ticket.
> - Imported from the archived `edurima-website` repo with full git history.

# Edurima

A simple, responsive coming-soon page: an original-mark/vector-wordmark brand lockup with a readable slogan, an explicit platform-under-construction announcement, production experience in cloud, infrastructure, and AI, three learning pillars (courses, live workshops, interactive labs), and the construction boost game. A coming-soon expert services section introduces consultations, cloud and infrastructure reviews, private courses, and tailored employee training including in-person sessions. Service requests are explicitly not open yet; there is no booking or enquiry form.

The game places nine blocks and supports scoring, up to a 3× streak, celebrations, replay, reset, pause/resume, keyboard-native buttons, and reduced-motion preferences. Scores are session-local game state, not platform development progress. No courses, checkout, accounts, or live labs are implemented yet.

Earlier generated hero artwork remains in the source assets for reference but is not used or loaded by this page.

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

The Sites deployment is public and requires no ChatGPT login. A custom-domain launch still needs DNS configured for both `edurima.com` and `www.edurima.com`. Use the exact A/CNAME and validation records supplied by the selected host; do not invent IP addresses. Preserve email MX/TXT records. Configure a canonical hostname redirect and confirm HTTPS on both names before announcing launch.

Hostinger DNS guide: https://www.hostinger.com/support/dns/

## Future platform

FastAPI is a suitable backend for identity integration, courses, learning tracks, purchases, workshop scheduling, and lab orchestration. Keep the frontend independently deployable. Add PostgreSQL and migrations when persistent data is needed. Validate payment webhooks and enforce course access on the backend. Provision labs asynchronously in isolated environments with resource limits and expiry.

Use a specialist video provider for transcoding, streaming, and multi-DRM rather than serving videos directly from FastAPI. Signed short-lived playback access, account/session controls, and user-specific watermarks can deter sharing, but cannot guarantee protection against all recording, especially external cameras. DRM support and capture restrictions vary by device/browser.

Start with a modular application; extract services when real scaling or isolation requirements justify it. The page uses system fonts and the supplied original brand lockup. Only the surrounding transparent SVG canvas was cropped for placement.


## Open the pre-sale (#25)

The booking button is ready in `dist/index.html` but hidden. On the opening day (planned: 5 January 2027):

1. Open <https://www.edurima.com/courses/live> in a private window and check that the group takes bookings.
2. In `dist/index.html`, delete the word `hidden` from `<section class="presale" ... hidden>`.
3. Publish `dist/` as described in [`hosting/README.md`](hosting/README.md).
4. Open edurima.com on a phone, in both languages, and press the button.

To close it again, put `hidden` back and publish. The early-bird price is shown by the platform, so it is never repeated here.

## Appearance and language

The header includes a light/dark toggle and an English/Arabic switch. Both choices are saved in browser localStorage (`edurima-theme` and `edurima-language`). On a first visit, the theme starts in light mode and the language starts in English, regardless of the system theme. Explicitly selected preferences are remembered. Preferences work without a backend or account.

- `dist/preferences-init.js` applies preferences before first paint.
- `dist/translations.js` contains the Arabic dictionary; English source text stays in the HTML.
- `dist/locale.js` updates page text, accessible labels, language and direction.
- `dist/preferences.css` contains theme colors, Arabic typography, responsive controls, and the wordmark/slogan alignment.
- `dist/app.js` translates game state and feedback without resetting the current build when changing language.

The original English wordmark is retained in both languages. The Arabic font is bundled locally, with its license in `dist/assets/NotoSansArabic-OFL.txt`.

Arabic startup runs before the page is revealed, preventing an English text flash on reload. The critical startup guard is inline in `dist/index.html`, and the dictionary/locale scripts run synchronously at the end of the body. If localization fails, DOMContentLoaded restores readable English content. Check this path with `node checks/locale-startup.cjs`.
