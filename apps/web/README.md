# Edurima Web (`apps/web`)

## Purpose

The student-, instructor- and admin-facing website at **www.edurima.com**, built with Next.js (App Router, TypeScript). It renders public pages (catalog, cohort pages) on the server for SEO and speed, and provides the logged-in experience (dashboard, checkout, joining live sessions, admin panel).

It holds **no business logic or data**: every decision (prices, access, enrollment) is made by the API (`apps/api`).

## Features

- **Languages (#83):** every page lives under `/ar/...` or `/en/...`. `src/proxy.ts` redirects other URLs using the saved choice (cookie) or the browser's languages; Arabic is the default. `<html lang dir>` follows the locale (Arabic is RTL). Strings live in `src/i18n/dictionaries/{en,ar}.json` (a test enforces identical keys). Built-in Next.js approach, no i18n library.
- **Security headers and CSP (#120):** `src/proxy.ts` gives every page a fresh nonce and a strict `Content-Security-Policy` (built by `lib/csp.ts`): scripts only with our nonce plus `'strict-dynamic'` (so Jitsi's `external_api.js` can load), no `unsafe-inline` scripts, `frame-ancestors 'none'`, `object-src 'none'`, the API, Jitsi and (for images and media) our storage as the only outside hosts, and `upgrade-insecure-requests` in production. Next.js stamps the nonce on its own scripts; the layout passes it to the theme boot script. `next.config.ts` adds `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, COOP, a `Permissions-Policy` (camera, microphone and screen sharing only for the Jitsi room) and HSTS in production, and drops `X-Powered-By`. A nonce can't live in a page built ahead of time, so pages render per request (`connection()` in the root layout; Cache Components and partial prerendering are off).
- **Design system (#84):** brand tokens in `globals.css` (same palette as the landing page) with a dark theme (`dark` class, saved in localStorage, applied before paint); fonts: Geist (Latin) and bundled Noto Sans Arabic; `components/ui/button.tsx`; use logical utilities (`ms-*`, `pe-*`, `start-*`) so RTL works automatically.
- **Design system "Blueprint & Blocks" (#189):** matches edurima.com (brand lockup with the three-colour slogan, pill buttons) with a playful engineering style: ink outlines, chunky `press` buttons with an offset shadow, `bg-blueprint` grid, `marker` highlight, and the original isometric `BuildCluster` illustration (`components/illustrations/`). Display fonts: Bricolage Grotesque (Latin) and Readex Pro (Arabic). Tokens and utilities live in `globals.css`; every animation stops under `prefers-reduced-motion`. Button variants: `primary`, `secondary`, `pill`, `ghost` (`components/ui/button.tsx`).
- **Full product range with feature flags:** `src/config/features.ts` marks each product (live courses, recorded courses, live workshops, labs, team training) `available` or `soon`. The whole range is visible everywhere (home "What Edurima offers" grid, header, `/courses` tabs, `/labs`, `/consulting`, the hero's `kubectl get trainings` card: Running/Pending); unlaunched products show the `UnderConstruction` view. Launching a product = flip one line and ship its screens.
- **Live courses and workshops (#194):** both are sold as cohorts. `/courses` lists `kind=live` and `/courses/workshops` lists `kind=workshop` with the shared `components/catalog/cohort-list.tsx`. Workshop cards carry a "Live workshop" label, and both kinds open at `/courses/live/<slug>`. Terms follow `docs/glossary.md`.
- **Logo block (#209):** mark + wordmark + "Understand. Build. Grow." is the brand and is never translated or mirrored (same English graphic in both languages, Latin brand font). It is only as wide as its content, so it sits at the same edge spacing in both directions.
- **Active section (#209):** `components/nav-links.tsx` highlights the current header tab (longest matching path, so `/courses/workshops` lights "Workshops") as a raised white pill, on desktop and in the mobile menu; streamed in Suspense because it reads the pathname.
- **App shell (#85):** header (brand lockup, navigation, language and theme pills, login; a mobile menu on small screens) and footer (Coursera-style: brand column with "Follow Edurima" icons, link columns Learn / Your account / Legal, copyright bar), skip-to-content link.
- **Typed API client (#86):** `src/lib/api/schema.d.ts` is generated from `apps/api/openapi.json` (`pnpm gen:api`; CI fails if stale). `lib/api/client.ts` (browser: cookies, CSRF header, refresh-and-retry on 401) and `lib/api/server.ts` (Server Components: public or cookie-forwarding client). `lib/api/errors.ts` translates API error codes.
- **Route guards (#87):** `lib/session.ts`: `getCurrentUser`, `requireUser`, `requireRole` (redirect to login with `next`). Protected pages render their dynamic part inside `<Suspense>`, as Cache Components requires.
- **Auth pages (#88-#91):** `/login`, `/signup`, `/verify-email`, `/forgot-password`, `/reset-password` (`components/auth/`, forms with zod + react-hook-form, server errors translated by code). The header shows "My learning" + log out when signed in (`HeaderAccount`, streamed inside Suspense).
- **Course catalog (#93):** `/courses` lists the live-course cohorts from `GET /catalog/cohorts` as boarding-pass cards (`components/catalog/cohort-card.tsx`: status, start date, seats meter, price). Streamed inside Suspense with a skeleton; if the API is down the page shows a friendly "unavailable" state instead of failing.
- **Cohort page (#94):** `/courses/live/[slug]` shows the course, the lecture schedule in the cohort's own time zone, seats left and EGP/USD prices. The booking button appears only when the `booking` flag is `available` and `bookingState()` (`lib/booking.ts`) is `open`: seats left, and more than an hour before the first lecture. The deadline is highlighted above the schedule; until checkout (#104) ships it shows "Booking opens soon" plus sign-up. Unknown slugs render the 404 page. Data loading lives in `lib/catalog.ts` (server-only).
- **SEO (#95):** per-cohort title, description, Open Graph and `ar`/`en` alternates (`generateMetadata`); `app/robots.ts` and a dynamic `app/sitemap.ts` (static pages plus every published cohort, both languages). The browser tab title ends with the brand in the page's language.
- **Formatting (`lib/format.ts`):** `formatMoney` (minor units), `formatDate`/`formatTime` (in a given time zone), `formatNumber` (Arabic-Indic digits in Arabic), `formatDateTime`; times always carry their GMT offset ("20:00 (GMT+2)"), because students live in several countries; mixed parts in RTL are isolated with `<bdi>`.
- **Legal pages (#24):** `/legal/terms`, `/legal/privacy` (Egypt PDPL 151/2020), `/legal/refunds`, `/legal/cookies`, fully static. Texts are plain data in `src/content/legal/{en,ar}.ts` (a test keeps sections identical in both languages); bump `LEGAL_UPDATED` when any text changes. Linked from the footer and the sitemap.
- **Not found:** `app/[lang]/not-found.tsx` is the 404 page in both languages, inside the header and footer; `[...missing]` catches every address without a page. It never says whether something exists but is closed to this account.
- **Checkout (#104):** `/checkout/[slug]` (login required): order summary, payment method cards (InstaPay now; Paymob shown as "soon" via the `paymob` flag), optional coupon, consent to the terms and refund policy. `components/checkout/checkout-form.tsx` posts `POST /checkout` with one `Idempotency-Key` per page visit, so double clicks never hold two seats; coupon errors show next to the field. The server always sets the price.
- **Order page (#104):** `/orders/[id]` (owner only; others get 404) shows each status: pending (seat held until a time, how to pay), paid (link to My learning), failed/expired (try again, contact support), refunded. Data via `lib/orders.ts`.
- **InstaPay payment (#106):** on a pending InstaPay order, `InstapayPanel` shows four numbered steps with Copy buttons (address, plain-digit amount, reference code) and `ReferenceForm` for the transaction reference (editable until confirmed). `AutoRefresh` re-renders the order every 30 s while the tab is visible, so it turns into "You're in!" once an admin confirms. Screenshot upload comes with the API's proof uploads (#152).
- **My learning (#129):** `/dashboard`: the next lecture across all groups (countdown via `Intl.RelativeTimeFormat`, Join button), then one card per group with upcoming lectures, past lectures ("recording coming soon" until the `recordings` flag) and an "Add to calendar" (.ics) link. The API decides when Join is possible; while a lecture is under 2 hours away the page re-renders every 30 s. Empty state links to the catalog. Data via `lib/learning.ts`.
- **Live room (#129):** `/live/[sessionId]` asks the API for a personal, short-lived Jitsi ticket and embeds the self-hosted meeting (`components/learning/live-room.tsx`, Jitsi IFrame API loaded from the meeting domain). On a fatal Jitsi error (e.g. a reconnect after the ticket expired) it fetches a new ticket and remounts, up to 3 times. Refusals (not open yet, ended, cancelled, not enrolled) show a clear message.
- **Silent session renewal:** access tokens last 15 minutes and the refresh cookie is only sent to the API's `/auth` path, so server-rendered pages can't renew it. `requireUser` sends visitors who still have a session (the `edurima_csrf` cookie) to `/session/refresh`, which renews it and returns to the page; the header mounts `SilentRefresh` for the same case. All renewals go through `refreshSession()` in `lib/api/client.ts`: one request shared per tab and serialized across tabs (Web Locks), because the API revokes a session when a rotated refresh token is reused.
- **Settings (#226):** `/settings` (login required): full name and the language of emails and notifications, saved with `PATCH /me`. Separate from the site language. Linked from the account menu and from every email footer. A second card changes the password with the current one (`POST /auth/password/change`, #251). Every password field has a Show/Hide button (`Field` with `reveal`).
- **Account menu (#219):** signed in, the header shows "My learning" as a link (highlighted on its pages) and a round initial that opens a menu (name and email, My learning, Admin for admins, Log out) with the current page highlighted; it closes on a link or an outside click (`components/account-menu.tsx`). The mobile menu shows the same items, highlighted the same way.
- **Admin look (#219):** each section has an icon on a coloured tile (`components/admin/section-icon.tsx`); the side nav highlights the current section softly; the overview cards show a live number per section (payments waiting, published courses, open groups, active coupons).
- **Admin area (#112):** `/admin/*` shares a layout whose guard requires the admin role (logged out: login with `next`; other roles: home). The API re-checks the role on every admin endpoint. Side navigation and overview cards come from `components/admin/sections.ts` (`ready: false` shows a "Soon" tag). Admins see an "Admin" link in the header and mobile menu.
- **Admin orders (#114):** `/admin/orders?status=` tabs (waiting, paid, expired, failed, refunded). Each card shows the student, course, amount, order number, the InstaPay code from the transfer note and the reference the student sent. "Confirm payment" asks a second time (amount, name, code) before `POST /admin/orders/{id}/mark-paid`; expired orders can be confirmed too (late money). Data via `lib/admin.ts`.
- **Admin cohorts (#113):** group names fill in from the course and full start date (`groupName` in `lib/format.ts`) until edited; `/admin/cohorts` (list), `/admin/cohorts/new` (created as a draft), `/admin/cohorts/[id]`: status moves (publish, running, completed, back to draft, cancel with confirmation), lectures (add, edit, cancel, delete while nobody booked), instructors (add by email, remove; #255) and the details form (course, bilingual names, address, start date, time zone, seats, optional EGP/USD price overrides). Lecture times are entered in the cohort's time zone and sent in UTC (`zonedToUtcIso` in `lib/format.ts`). API rule violations (`no_lectures`, `has_students`, …) show as translated messages (`components/admin/problem.ts`). Orders can also be found by order number.
- **Admin enrollments (#115):** `/admin/enrollments?cohort=`: pick a group (plain GET form), see who is enrolled (name, email, status, source, order number, date in the group's time zone) and download the CSV straight from the API.
- **Admin coupons (#115):** `/admin/coupons`: create percent or fixed (EGP/USD) codes with optional dates (Cairo days), total and per-student limits and a target group; switch them on or off. Used coupons keep their terms (the API refuses changes and there is no delete).
- **Soft signals (#172):** `components/learning/use-soft-signals.ts` pauses both video players when the tab is hidden or the window loses focus (and goes on when the student returns), and tells them to show a note when developer tools look open. Deterrence only, not protection: see `docs/architecture/security.md`.
- **App-only videos (#170):** courses and lessons marked `app_only` show "Watch this lesson in the app" instead of the player; the API refuses the video too. The admin checkboxes appear when the `apps` flag is `available`.
- **Recording attempts (#169):** `/admin/protection` lists accounts whose app reported several attempts to record a video. The section appears with the `apps` flag.
- **Recorded courses (#30):** `/courses/recorded` lists them, `/courses/recorded/[slug]` shows the outline and price, `/checkout/course/[slug]` uses the same checkout form. All three follow the `recordedCourses` flag. In `/admin/courses/[id]`, "Add a live group's recordings" turns a group into lessons.
- **Admin courses (#213):** `/admin/courses` (list with type, price, status, number of groups), `/admin/courses/new`, `/admin/courses/[id]`: bilingual titles, summaries and descriptions, teaching language, type, EGP/USD prices and status (draft, published, archived). Publishing needs both summaries; a course with groups can't change type. The new-cohort page links here when a course is missing.
- **Admin audit log (#153):** `/admin/audit?target=&before=`: every admin change, newest first, with the action, the admin, the time (Cairo), the IP and each changed field before and after. Filter by kind (orders, coupons, courses, cohorts, lectures); "Older entries" pages back. Read-only. The admin layout grid uses `minmax(0,1fr)` columns so the scrolling nav row can't widen the page on phones.
- **Community (#360):** `/community` (login required): spaces, latest / unanswered / my posts, search; `/community/new`, `/community/[postId]` (comments, one level of replies, accepted answer, likes, reports; pin and lock for staff), `/community/[postId]/edit` and `/community/notifications` (latest notices, email switch). Members' texts are plain text: `lib/community-text.ts` splits them into paragraphs, code and `http(s)` links, and React escapes them, so there is no HTML to clean. Each text picks its own direction (`dir="auto"`); code is always left to right. Images go from the browser straight to storage and appear once the worker has cleaned them; meanwhile the author's page refreshes itself.
- **Admin community (#361):** `/admin/community`: reported posts and comments (keep, take down, suspend the writer), suspended members, and the spaces (add, edit, order, close; one per course). The overview card shows how many reports wait. Every action is in the audit log.
- **Admin NextGen courses (#370):** the course page has a section for ages 9 to 17: subject, ages, secondary track, what is needed and built, and the curriculum (add, order, remove units; saved as a whole list).
- **Edurima NextGen (#371):** `/nextgen` (choose an age, or the secondary school track), `/nextgen/9-11`, `/12-14`, `/15-17` and `/secondary` (programming and AI courses), `/nextgen/courses/[slug]` (curriculum, project, groups). Age groups are in `src/config/nextgen.ts`; a course shows on every page its ages touch. Booking uses the usual group page, `/courses/live/[slug]`. Without an open group, the page offers an email when one opens (needs an account). A recorded course (#403) shows its lessons and a buy button instead, and is bought on `/checkout/course/[slug]`, which asks who the student is. Admins start one with "Make a recorded version" on a live course's page.
- **Games (#406):** `/nextgen/games` and `/nextgen/games/[slug]`, also listed on the age pages by `components/games/game-sections.tsx`. `game-player.tsx` runs the file in a sandboxed frame from the API; `lib/csp.ts` allows that frame. Admins manage them on `/admin/games`. How to make one: `docs/games.md`.
- **Safety of ages 9 to 17 (#375):** `/legal/young` tells guardians the safety, privacy and AI rules for each age (lawyer review, like the other legal texts). The API enforces the rules: no community (403 `young_account`, explained on `/community`), and a short name without an email in live rooms. The live room also starts with camera and microphone off when the ticket says `young`.
- **Exercises (#376):** `/exercises` and `/exercises/[id]` for students (also on My learning and the course page), and an editor with results under `/admin/courses/[id]/exercises`. The API marks every try and sends the right answers only after the last one, so nothing here may rely on having them earlier.
- **Points (#377):** `/points` shows a student aged 9 to 17 their points and the weekly board of their age group; `/admin/points` sets the values and shows the names behind the nicknames. The API decides the group and never sends a name to students. A guardian's switch is on the Family page. The board is part of the consent text.
- **Guardian's page (#378):** `/family` shows a summary of each child and the switch for the weekly email (`#weekly-email`, where the email links to); `/family/[childId]` shows the next lecture, attendance, recorded courses, exercises and points. Somebody else's child is a 404 from the API.
- **For organisations (#380):** `/institutions` asks who the visitor is; `/institutions/schools`, `/universities` and `/companies` show the solutions, how we work and common questions, then the form (`POST /leads`). `src/config/institutions.ts` lists the services of each audience, in the order of the page and of the form. The old `/consulting` address redirects to the companies page.
- **Admin organisations (#381):** `/admin/organisations` lists schools, universities and companies; `/admin/organisations/[id]` has their details and agreements (courses, seats, dates). A draft gives no access; activating and ending ask first. The API works out the state of an agreement from its dates.
- **Organisations (#382):** `/organisations/[id]` is for a school's, university's or company's managers (seats, classes, staff, invitations) and teachers (their own classes); `/organisations/[id]/classes/[classId]` has the people of a class, invitations by email, and accounts for students without one. Our admins open the same pages from `/admin/organisations/[id]`. `/join` is where invited people answer; it needs a login with the invited email, so the link has no secret. `lib/people-list.ts` reads pasted lists and CSV files. `organisation.consentItems` is a legal text: change `CONSENT_VERSION` in the API's `organisations/classes.py` with it.
- **Courses through an organisation (#383):** "My learning" has a card for each class, with its courses and the day the agreement ends (`components/organisations/my-classes.tsx`). On the class page our admins choose the private group that teaches each live course (`class-groups.tsx`); a group becomes private from its own admin page.
- **Progress of a class (#384):** `/organisations/[id]/classes/[classId]/progress` shows the class in a few numbers, a line per student, one student's details (`?student=`) and each exercise. The API counts; `components/organisations/class-progress.tsx` only shows. The CSV links go straight to the API.
- **Sample curriculum (#385):** `/institutions/curriculum` shows schools how we write a curriculum, a plan for each grade from primary 4 to secondary 3, and one complete lesson. It is static. The texts are in `src/content/curriculum/{en,ar}.ts`; a test keeps both languages the same shape and checks that the lesson counts and minutes add up.
- **Projects (#385):** `/admin/projects` lists the work we do for organisations, open ones first, with late ones marked. Adding, changing and files are on `/admin/organisations/[id]`. `components/admin/file-list.tsx` is the shared upload list for lesson files and project files.
- **Family (#373):** `/family` is where a guardian adds children and manages their accounts, passwords and the agreement (`src/components/family`). Its text is legal: change `CONSENT_VERSION` in the API with `family.consentItems`. A child logs in with a username on the usual login page. `/admin/young-students` lists them for the admin.
- **Booking for ages 9 to 17 (#374):** `/checkout/[slug]` first asks who the student is (`components/checkout/student-step.tsx`; the choice is `?student=`, which emails to guardians use too). A child under the consent age gets "Ask my parent or guardian" instead of the form. A full group asks the same before its waitlist (`components/catalog/young-waitlist.tsx`). The rules come from `GET /checkout/students`; `lib/checkout-students.ts` only decides what to show. The texts name the consent age (15): change them with `GUARDIAN_CONSENT_AGE`.

## Layout

```
apps/web/
├── src/app/[lang]/     App Router: localised routes, root layout, pages
├── src/proxy.ts        Locale redirect and per-request CSP nonce (formerly middleware)
├── src/i18n/           Locales, dictionaries (en.json, ar.json), loader
├── src/components/     Header, footer, switches, ui/ primitives
├── src/content/        Long-form texts as data (legal pages)
├── src/lib/            API clients, error mapping, session guards, cn()
├── src/fonts/          Bundled Noto Sans Arabic (+ OFL license)
├── public/             Static files served as-is (brand/email-mark.png: the round logo mark for emails, 4x PNG with transparent margins)
├── next.config.ts      Next.js config (standalone output for Docker, security headers)
├── vitest.config.ts    Unit/component test config (jsdom)
├── e2e/                Playwright end-to-end tests (see e2e/README.md)
├── playwright.config.ts End-to-end test config
├── eslint.config.mjs   Lint rules (eslint-config-next)
├── .prettierrc.json    Formatting (with Tailwind class sorting)
├── AGENTS.md           Notes generated by Next.js for AI agents (keep it)
└── Dockerfile          Production image
```

## Public interface

Web pages only. No other package imports from `apps/web`.

## Connections

- **Depends on:** `apps/api` over HTTP (typed client generated from the API's OpenAPI schema, #86).
- **Served through:** Cloudflare (CDN, WAF) → Kubernetes ingress → this app's pods.

## Configuration

| Variable           | Meaning                                                                                                       |
| ------------------ | ------------------------------------------------------------------------------------------------------------- |
| `PUBLIC_API_URL`   | API URL used by the browser (default `http://localhost:8000`)                                                 |
| `API_INTERNAL_URL` | API URL used by the Next.js server (in-cluster); defaults to `PUBLIC_API_URL`                                 |
| `SITE_URL`         | Public site URL for the sitemap and robots (default `https://www.edurima.com`)                                |
| `JITSI_DOMAIN`     | Jitsi host allowed by the CSP and Permissions-Policy (default `meet.edurima.com`)                             |
| `STORAGE_ORIGIN`   | Origin of signed recording URLs, allowed by the CSP for upload and playback (default `http://localhost:9000`) |

All of them are read when the server runs, never at build time (`src/lib/runtime-config.ts`, #58), so one image serves every environment. The browser gets the API URL from the `data-api-url` attribute on `<html>`; never put a secret in `PUBLIC_API_URL`. Don't add `NEXT_PUBLIC_*` variables: Next.js bakes them into the build.

## How to run and test

```sh
pnpm install                       # from the repository root (pnpm workspace)
pnpm --filter @edurima/web dev     # http://localhost:3000
pnpm --filter @edurima/web test    # Vitest
pnpm --filter @edurima/web lint
pnpm --filter @edurima/web typecheck
pnpm --filter @edurima/web build
pnpm --filter @edurima/web gen:api   # after API changes
pnpm --filter @edurima/web test:e2e  # Playwright, needs the whole stack running (e2e/README.md)
```

Or run the whole stack with `make dev` from the repository root.

> Next.js 16 changed several APIs. Read the bundled guides in `node_modules/next/dist/docs/` before using a Next.js feature (see `AGENTS.md`).
