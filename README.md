# Edurima Platform

> **Understand. Build. Grow.**
> Edurima is a technical academy for **AI, Cloud, DevOps and Infrastructure**, taught from real production experience. This repository holds everything for Edurima's own learning platform: live cohorts, recorded courses, hands-on labs, and later a multi-tenant LMS that other academies can buy.

| | |
| --- | --- |
| **Status** | Pre-launch. The planning and tickets are done; the platform code is starting now. |
| **First milestone** | First paid **live Kubernetes cohort** on sale **15 Jan 2027**, with pre-sale from 5 Jan 2027 |
| **Live today** | Coming-soon page at [edurima.com](https://www.edurima.com) (`apps/temp-landing-page`) |
| **Languages** | English and Arabic (full right-to-left support) |
| **Markets** | Egypt first (EGP), plus international students (USD) |

---

## Contents

1. [The business](#1-the-business)
2. [Roadmap](#2-roadmap)
3. [Repository layout](#3-repository-layout)
4. [Architecture](#4-architecture)
5. [Tech stack, and why](#5-tech-stack-and-why)
6. [Core domain and data model](#6-core-domain-and-data-model)
7. [Payments](#7-payments)
8. [Video and content delivery](#8-video-and-content-delivery)
9. [Environments, CI/CD and operations](#9-environments-cicd-and-operations)
10. [Cost model](#10-cost-model)
11. [How we work: tickets, labels, branches](#11-how-we-work-tickets-labels-branches)
12. [Local development](#12-local-development)
13. [Security and secrets](#13-security-and-secrets)
14. [Glossary](#14-glossary)

---

## 1. The business

### What Edurima sells

| Offering | What the student gets | Status |
| --- | --- | --- |
| **Live workshops and cohorts** | Scheduled live sessions in a group with a seat limit. Recordings come included. | Phase 1: on sale 15 Jan 2027 |
| **Recorded courses** | Self-paced video courses made from cohort recordings. New modules release weekly (a "drip"). | Phase 2: Feb–Mar 2027 |
| **Hands-on labs** | A real, temporary Kubernetes environment in the browser, with auto-graded tasks | Phase 3: second half of 2027 |
| **Expertise on request** | One-to-one consultations, cloud and infrastructure reviews, private and team training (including on-site for companies) | Request form in phase 2 |

The first product is a **paid live Kubernetes cohort**, built from the "Kubernetes with Abdelrahman" live series (six episodes: why Kubernetes, architecture, workloads and resources, networking and storage, cluster operations, production practices).

**Why live first:** a cohort needs a syllabus and a schedule, not finished videos, so it can be sold right away. Every session is recorded, and **those recordings become the recorded course** in phase 2 with no separate recording effort.

### Who it is for

- **Individuals:** engineering students and working engineers who want production-grade cloud and DevOps skills, in Arabic or English.
- **Companies:** teams that need training on their own stack, or a review of their infrastructure.

### Why Edurima is different

- **Taught by someone who runs production.** The founder is a Senior Site Reliability Engineer, CKAD certified, and an experienced instructor (Udacity, NTI, Cloud Native Base Camp).
- **Arabic-first, not translated as an afterthought.** Every page, email and course page exists in both languages, with proper right-to-left layout.
- **Hands-on.** Labs on real clusters are on the roadmap, which most Arabic-language platforms don't offer.

### Long-term direction: the LMS product

Edurima itself is **tenant #1** on its own platform. Once the academy has paying students, the same code becomes a **white-label, multi-tenant LMS** sold to other academies, with a strong focus on the Middle East (Arabic, local payment gateways). The design choices that make this possible are already in place from day 1 (see [§6](#6-core-domain-and-data-model)).

### Year-1 financial principle

**Fixed costs close to $0 until revenue arrives.** Everything runs on free tiers or self-hosted open-source software. The only real cost is a percentage fee per sale. We start paying for a service only once monthly revenue is at least **10× its cost**.

---

## 2. Roadmap

| Phase | Label | Goal | Target |
| --- | --- | --- | --- |
| 1 | `phase:1-launch` | Sell live cohorts: accounts, cohort pages, checkout, gated join links, reminders, admin | **15 Jan 2027** |
| 2 | `phase:2-recorded-courses` | Recorded courses from cohort recordings: video pipeline, secure playback, drip, USD checkout (Paddle), consulting requests | 31 Mar 2027 |
| 3 | `phase:3-labs` | Browser-based Kubernetes labs on per-student namespaces | 31 Dec 2027 |
| 4 | `phase:4-lms-product` | Multi-tenant LMS: tenant sign-up, custom domains, billing, white-label | 2028 |

**Phase 1 timeline (weekly):**

| Window | Work |
| --- | --- |
| 13 Dec 2026 | Apply to Paymob (onboarding can take weeks) |
| 13–20 Dec | Monorepo scaffold, infrastructure (VM, k3s, Argo CD, CI), PostgreSQL |
| 14–27 Dec | API foundation, data model, auth |
| 13 Dec – 3 Jan | Plan cohort #1: syllabus, schedule, price (owner task) |
| 21 Dec – 3 Jan | Web foundation, catalog and cohort pages (EN/AR) |
| 26 Dec – 6 Jan | Cohorts, sessions, gated join links, reminders, student dashboard |
| 28 Dec – 7 Jan | Checkout: Paymob and InstaPay |
| **31 Dec** | **Checkpoint:** if behind, cut scope, not the date |
| **5 Jan 2027** | **Pre-sale opens** on edurima.com |
| 6–12 Jan | Admin panel, QA, beta with 5 students |
| **15 Jan 2027** | **Launch**: seats on sale; first session late January |

**Full diagram of phases → epics → dev tasks: [`docs/roadmap.md`](docs/roadmap.md).**

Every ticket lives in [GitHub Issues](../../issues), labelled with its phase and assigned to the matching milestone. Phase-1 features are **epics** broken into concrete dev tasks (sub-issues).

---

## 3. Repository layout

This is a **monorepo**: every part of the platform lives here and is versioned together.

```
edurima-platform/
├── apps/
│   ├── api/                  (planned, #1, #7) FastAPI backend
│   ├── web/                  (planned, #1, #10) Next.js frontend
│   └── temp-landing-page/    TEMPORARY: the coming-soon page live on edurima.com today
├── infra/                    infrastructure as code (Helm chart done, #58; Terraform and Argo CD planned)
│   ├── terraform/            Oracle Cloud VM, Cloudflare DNS and R2
│   ├── k8s/                  Kubernetes manifests / Helm values per app
│   └── argocd/               Argo CD "app-of-apps" (what runs in which environment)
├── docs/                     Scalability rules, documentation standard, ADRs, runbooks
├── tests/load/               k6 launch-day load test and results (#124)
├── .github/workflows/        CI pipelines: api, web, e2e, audit, images
├── .gitignore
└── README.md                 This file
```

Folders marked *planned* are created by the ticket shown next to them.

### `apps/api` (planned): the backend

The FastAPI service that holds all business logic. It is a **modular monolith**: one deployable service, split internally into modules with clear boundaries, so a module can be extracted into its own service later if scale demands it.

| Module | Responsibility |
| --- | --- |
| `auth` | Sign-up, login, email verification, password reset, roles, sessions |
| `catalog` | Courses, pricing, publishing |
| `cohorts` | Cohorts, sessions, seats, waitlist, join links |
| `learning` | Enrollments, lesson access, weekly drip, progress (phase 2) |
| `community` | Spaces, posts, questions and answers between members, moderation |
| `billing` | Orders, coupons, the payment-provider adapters (Paymob, InstaPay, Paddle) |
| `media` | Video upload, transcoding jobs, signed playback URLs |
| `notifications` | Emails, calendar invites, session reminders (through the queue) |
| `admin` | Endpoints for the admin panel |
| `core` | Config, database, tenancy, queue and outbox, cache, logging, metrics |

Modules own their tables and talk to each other only through service interfaces or events, and provider SDKs live only in `adapters/`. Each module has its own README. See [scalability rules](docs/architecture/scalability.md).

### `apps/web` (planned): the frontend

The Next.js app at **www.edurima.com**: public catalog and course pages (rendered on the server for SEO), the student dashboard, the lesson player, checkout and the admin panel. URLs are `/en/...` and `/ar/...`. It talks only to the API, through a typed client generated from the API's OpenAPI schema.

### `apps/temp-landing-page`: TEMPORARY

The static coming-soon page live on **www.edurima.com** until the platform is deployed there: bilingual EN/AR, light/dark theme, and a small "boost the build" mini-game. It was imported with its full git history from the now-archived `edurima-website` repo.

- **How it is deployed:** the static files in `dist/` are published by hand through OpenAI Sites (`.openai/hosting.json`). It is **not** part of the platform CI/CD.
- **What happens to it:** once `apps/web` is deployed, www.edurima.com points to the platform and this page is **archived** (the code stays, nothing serves it).

| Inside it | What it is |
| --- | --- |
| `dist/` | The live site: HTML, CSS, JS, EN/AR translations, assets |
| `app/` | A minimal FastAPI starter that can serve the page locally. Not used in production. |
| `checks/` | A Node script that checks the Arabic page loads without a flash of English |
| `docs/` | Notes on hero artwork |
| `hosting/` | How the domain, DNS and hosting are set up today, and how to move them |

### `infra/`: infrastructure as code

Everything about servers, DNS, storage and deployments is code. The whole environment can be rebuilt from this folder.

- **`terraform/`** creates the Oracle Cloud VM and network, Cloudflare DNS records and R2 buckets. Its state is stored in R2.
- **`k8s/`** holds the Kubernetes manifests and Helm values. Done: the shared `charts/app` chart for the api, worker and web, with `values/{staging,prod}` (#58; see [its README](infra/k8s/charts/app/README.md)). Coming: PostgreSQL, monitoring and the video-transcoding jobs.
- **`argocd/`** describes which apps run in `staging` and `prod`. Argo CD watches this folder and applies changes automatically (GitOps).

### `docs/`

- [`docs/architecture/scalability.md`](docs/architecture/scalability.md): **binding** scalability and portability rules: stateless services, provider adapters, the data-layer design, and the scale-up path to AWS.
- [`docs/architecture/security.md`](docs/architecture/security.md): **binding** security rules: edge, Kubernetes, supply chain, app, payments, privacy, and content protection for live sessions and recordings.
- [`docs/standards/documentation.md`](docs/standards/documentation.md): **binding** documentation rules: a README per module and a comment above every code block.
- [`docs/adr/`](docs/adr/): Architecture Decision Records (why we chose X over Y).
- [`docs/runbooks/`](docs/runbooks/): operating runbooks, starting with [incident response](docs/runbooks/incident-response.md) (severity, contain, rotate secrets, restore, notify, post-mortem).
- Runbooks (restore the database, rotate a secret, handle an incident) are added with the infrastructure tickets.

`CLAUDE.md` summarises these rules for AI assistants working in the repo, and `.github/pull_request_template.md` enforces them in every PR.

---

## 4. Architecture

```mermaid
flowchart LR
    S([Student browser<br/>EN / AR]) --> WEB

    subgraph VM[Oracle Cloud free ARM VM 2 OCPU / 12 GB · k3s]
        WEB[Next.js web<br/>www.edurima.com] --> API[FastAPI API<br/>api.edurima.com]
        API --> DB[(PostgreSQL<br/>CloudNativePG)]
        API --> JOB[ffmpeg transcode<br/>Kubernetes Jobs]
        MON[Prometheus · Grafana · Loki] -.-> API
    end

    subgraph CF[Cloudflare]
        R2[(R2: videos<br/>+ backups)]
        WK[Worker:<br/>signed URL check]
    end

    API -- signed URLs --> WK --> R2
    JOB --> R2
    DB -. nightly backups .-> R2
    API <--> PAY[Paymob · InstaPay<br/>later Paddle]
    API --> MAIL[Brevo SMTP]

    GH[GitHub Actions<br/>build images to GHCR] --> ARGO[Argo CD] --> VM
```

**How a purchase works:** the student opens a course page → clicks buy → the API creates a **pending order** → the student pays on Paymob (or sends an InstaPay transfer) → Paymob calls the API's **webhook**, which is signature-verified → the order becomes **paid** → an **enrollment** is created → the student gets a receipt email, a calendar invite and reminders, and sees each session's join link from 15 minutes before it starts.

**How a video plays (phase 2):** the player asks the API for a lesson → the API checks enrollment and the release date → it returns a **short-lived signed URL** → a Cloudflare Worker validates the signature and serves the HLS playlist and segments from R2. Without a valid, unexpired signature, nothing is served.

---

## 5. Tech stack, and why

| Layer | Choice | Why |
| --- | --- | --- |
| Backend | **Python 3.12, FastAPI**, SQLAlchemy 2, Alembic, Pydantic v2 | Fast to build, typed, automatic OpenAPI docs; Python is the team's strongest language |
| Frontend | **Next.js 16** (App Router, Cache Components, TypeScript), built-in i18n (`[lang]` routes + proxy + dictionaries), Tailwind v4 | Server-side rendering for SEO, a mature i18n/RTL story, and the biggest ecosystem, which matters when the LMS is sold |
| Database | **PostgreSQL 16** via the CloudNativePG operator | Reliable and relational; row-level security later enforces tenant isolation |
| Runtime | **k3s** on an Oracle Cloud Always Free ARM VM (2 OCPU, 12 GB, free account without the Pay As You Go upgrade) | Production-grade Kubernetes on a free VM; the same cluster later hosts student labs. Fits ~9–10 GB at launch; CPU during live lectures is the limit, so Jitsi moves out first. Setup and limits: [`docs/runbooks/oracle-cloud-setup.md`](docs/runbooks/oracle-cloud-setup.md) |
| Delivery | **Argo CD** (GitOps), **GitHub Actions**, **GHCR** | Every deploy is a git commit, and rollbacks are a revert; images are built for ARM64 and AMD64 |
| Ingress / TLS | Traefik, cert-manager, Let's Encrypt | Free, automatic HTTPS |
| Secrets | Sealed Secrets (or SOPS) | Secrets can be stored encrypted in git and stay safe |
| Video | **Cloudflare R2** + encrypted HLS (ffmpeg) + a signed-URL Worker + invisible forensic watermark + DRM later | 10 GB free and **no egress fees**, which matters most for video |
| Email | Brevo SMTP (free tier) | Transactional email: verification, receipts, new-lesson alerts |
| Payments | **Paymob** (Egypt), manual **InstaPay**, **Paddle** later (USD) | Paymob covers local cards, wallets and Fawry; Stripe does not onboard Egyptian businesses |
| Observability | Prometheus, Grafana, Loki, Uptime Kuma, OpenTelemetry | Metrics, logs, traces and uptime alerts, all self-hosted |
| DNS / CDN | Cloudflare (moving from Hostinger, #42) | Free DNS and CDN, managed with Terraform |

---

## 6. Core domain and data model

Every table has a **`tenant_id`**. Today there is one tenant (Edurima). In phase 4, PostgreSQL row-level security enforces isolation between academies, so selling the LMS needs no rewrite.

Text that students see is stored in both languages (`title_en`, `title_ar`), and prices are stored in both currencies (`price_egp`, `price_usd`).

| Entity | Meaning | Needed |
| --- | --- | --- |
| `tenants` | An academy using the platform (Edurima = #1): name, domain, branding, default currency | Launch |
| `users` | Students, instructors, admins; locale preference; role | Launch |
| `courses` | A product: recorded or live, bilingual title and description, prices, status | Launch |
| `cohorts` | A live group: start date, seat limit, status (open / full / running / done) | Launch |
| `sessions` | A scheduled live session: start time, duration, meeting link, recording link | Launch |
| `enrollments` | A user's access to a cohort or course; source = paid / manual / free | Launch |
| `orders` | A purchase attempt: amount, currency, provider, provider reference, status | Launch |
| `coupons` | Discount codes (early-bird pre-sale) | Launch |
| `lessons` | A recorded-course unit: order, video, attachments, **`release_at`** for weekly drip | Phase 2 |
| `videos` | A file in R2: HLS status, duration | Phase 2 |
| `progress` | Lessons a user completed | Phase 2 |
| `lab_templates`, `lab_instances` | Lab definitions and running student environments | Phase 3 |

**Order lifecycle:** `pending → paid → (refunded)`, or `pending → failed`. Transitions are idempotent, so the same webhook received twice never enrolls a student twice.

---

## 7. Payments

| Method | For | Fee (approximate) | Notes |
| --- | --- | --- | --- |
| **InstaPay / bank transfer** | Egypt | 0% | Manual: the student sends a reference and an admin marks the order paid. Works on day 1, even before Paymob is approved. |
| **Paymob** | Egypt + foreign cards | ~2.75% + EGP 3 per local card payment, no monthly fee | Cards, mobile wallets, Fawry. Settles in EGP. Onboarding in progress (#18). |
| **Paddle** (phase 2) | International, USD | 5% + $0.50 | Merchant of record: handles international sales tax |

All providers sit behind a single **`PaymentProvider` interface**, so a new gateway is a new adapter, not a rewrite. In phase 4, each academy plugs in its own credentials.

---

## 8. Video and content delivery

Paid content is **never** put on YouTube or any public host. Phase 1 cohort recordings are stored in private R2 and played only through our player with short-lived signed URLs that renew automatically, with unlimited replays. There are no visible watermarks; leaks are traced with an invisible forensic watermark, and recording is blocked with DRM and the apps (phase 2). Phase 2 adds the full pipeline below, and the recordings become the recorded course. Live sessions run on self-hosted Jitsi with a personal join token per student. See [security §7](docs/architecture/security.md#7-content-protection-live-sessions-recordings-course-material).


1. An admin uploads an MP4 **directly to R2** through a presigned URL. The file never passes through the API.
2. A **Kubernetes Job** runs ffmpeg to produce HLS at 360p, 720p and 1080p, plus thumbnails.
3. The lesson becomes playable when it's ready and its `release_at` date has passed (weekly drip).
4. Playback uses **short-lived signed URLs**, checked at the edge by a Cloudflare Worker. Invisible forensic watermarking and DRM (for example Bunny Stream) are options for later if piracy becomes a problem.

---

## 9. Environments, CI/CD and operations

| Environment | URL | Deploys when |
| --- | --- | --- |
| Local | `localhost` | Docker Compose (#1) |
| Staging | `staging.edurima.com` | Every merge to `main` |
| Production | `www.edurima.com`, `api.edurima.com` | A promoted, tagged release |

**Pipeline:** pull request → lint, type-check, tests and a Trivy image scan → merge → build multi-arch images and push them to GHCR → the manifest's image tag is updated in git → Argo CD syncs the cluster.

**Images:** `.github/workflows/images.yml` builds the `prod` targets of `apps/api` and `apps/web`, scans them with Trivy (fails on fixable HIGH/CRITICAL) and, on `main`, pushes `ghcr.io/<owner>/edurima-{api,web}:<commit-sha>` and `:main` for linux/amd64 and linux/arm64. Pull requests that touch a Dockerfile or lock file build and scan without pushing; a weekly run rebuilds from fresh base images (#61). The prod stages run `apt-get upgrade` because base tags lag behind Debian security fixes. With the repository variable `IMAGE_SIGNING=true`, each pushed image is signed with cosign keyless (GitHub OIDC) and carries a signed SPDX SBOM from syft; the workflow verifies both before finishing (#148). Check an image by hand with `cosign verify --certificate-identity https://github.com/<owner>/edurima-platform/.github/workflows/images.yml@refs/heads/main --certificate-oidc-issuer https://token.actions.githubusercontent.com <image>@<digest>`.

**Dependency audit:** `.github/workflows/audit.yml` runs `pip-audit` on `uv.lock` and `pnpm audit --prod --audit-level high` whenever a lock file changes, on every push to `main`, and every Monday (#253).

**Code and secret scanning:** `.github/workflows/security.yml` runs Semgrep (SAST) and gitleaks (whole history) on every PR and push to `main`. All actions are pinned by commit SHA and updated weekly by Dependabot (#147). See [`docs/security/README.md`](docs/security/README.md).

**Operations:**
- **Backups:** PostgreSQL base backups and WAL archiving go to R2. A restore is tested before launch (#6).
- **Monitoring:** Grafana dashboards for API latency and errors, payments and video jobs; alerts within 2 minutes of an outage (#22).
- **Disaster recovery:** the VM is disposable. Terraform plus Argo CD rebuild everything, then the database is restored from R2.

---

## 10. Cost model

| Item | Year-1 cost |
| --- | --- |
| Server (Oracle Always Free ARM VM, 2 OCPU / 12 GB) | $0 (free account; it cannot be charged) |
| Database, monitoring, CI/CD (self-hosted / GitHub free) | $0 |
| Video storage and delivery (R2, 10 GB free, no egress fees) | $0 at launch size |
| DNS, CDN, landing page | $0 |
| Email (Brevo free tier) | $0 |
| Domain | Already paid (Hostinger) |
| **Per sale** | ~3% (Paymob) · 0% (InstaPay) · 5% + $0.50 (Paddle) |

**Upgrade triggers:** move to a paid ARM VM (Hetzner CAX21 at about €7/month, or CAX31 at about €13/month) after the first paying cohort, or earlier if Oracle has no A1 capacity or live lectures saturate the 2 OCPU (move Jitsi first). Add paid worker nodes when labs need capacity. Use paid video DRM only if piracy shows up.

---

## 11. How we work: tickets, labels, branches

- **Tickets:** [GitHub Issues](../../issues). Each one says what to build and has a **"Done when"** line that defines finished.
- **Phase labels:** `phase:1-launch`, `phase:2-recorded-courses`, `phase:3-labs`, `phase:4-lms-product`.
- **Area labels:** `area:backend`, `area:frontend`, `area:infra`, `area:content`. Features are `type:epic` issues; their concrete dev tasks are **sub-issues**, each about half a day to a day of work.
- **Milestones:** one per phase, with a due date. They track progress toward each target.
- **Board:** a GitHub Project with Todo / In progress / Done columns and a timeline view.
- **Branches:** `main` is always deployable. Work happens on short-lived branches (`feat/<issue>-short-name`, `fix/...`) and merges through a pull request that links its issue (`Closes #12`).
- **Commits:** [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `chore:`, `docs:`).

---

## 12. Local development

You need Docker (or Colima), `uv`, `pnpm` and Node. The whole stack runs with Docker Compose: PostgreSQL, Valkey, Mailpit, MinIO, the API, the worker and the web app, with hot reload.

First time:

```sh
make setup                    # dependencies, git hooks and .env
docker compose up -d --build  # start everything
cd apps/api
export DATABASE_URL=postgresql+asyncpg://edurima:edurima-dev-only@localhost:5432/edurima
uv run alembic upgrade head   # create the tables
uv run python -m edurima.seed # the admin account; prints its password once
uv run python -m edurima.demo # optional: small demo data; prints its password once
```

After that, `docker compose up -d` is enough. After `git pull`, run `docker compose up -d --build` and `alembic upgrade head` again.

| Address | What it is |
| --- | --- |
| http://localhost:3000 | The website |
| http://localhost:8000/docs | The API |
| http://localhost:8025 | Every email the platform sends (nothing leaves your computer) |
| http://localhost:9001 | Stored files |

The demo data has one NextGen course with a group, one school with a class, and seven accounts: an instructor, a school manager, a teacher, a guardian and three children. Managers, teachers, instructors and admins are asked to set up an authenticator app the first time. `uv run python -m edurima.demo --remove` takes the data away again. It refuses to run on a server.

Checks: `make test` and `make lint`. Tests need their own database; see [`apps/api/README.md`](apps/api/README.md).

---

## 13. Security and secrets

The full, binding rules, including how live sessions and recordings are protected from piracy, are in [`docs/architecture/security.md`](docs/architecture/security.md). Summary:

- **Never commit secrets.** `.env*`, keys, kubeconfigs and `*.tfvars` are git-ignored. Cluster secrets are stored encrypted (Sealed Secrets / SOPS).
- **Passwords** are hashed with argon2. Sessions use httpOnly cookies with short-lived tokens and refresh rotation.
- **Payment webhooks** are accepted only with a valid HMAC signature. The price always comes from the server, never from the browser.
- **Before launch:** an OWASP ASVS level-1 review of auth and payments, rate limiting, security headers and dependency scanning (#23).
- **Before the LMS is sold:** an external penetration test.

---

## 14. Glossary

| Term | Meaning |
| --- | --- |
| **Cohort** | A group of students taking a live course together, on fixed dates |
| **Drip** | Releasing lessons on a schedule (one module a week) instead of all at once |
| **Tenant** | An academy using the platform. Edurima is tenant #1. |
| **Multi-tenant / white-label** | One platform serving many academies, each with its own brand and domain |
| **Merchant of record** | A payment company that legally sells on your behalf and handles international tax (Paddle) |
| **HLS** | HTTP Live Streaming: video split into small segments at several qualities |
| **GitOps** | The cluster's state is defined in git; Argo CD keeps the cluster in sync with it |
| **k3s** | A lightweight, certified Kubernetes distribution suited to small servers |
| **R2** | Cloudflare's S3-compatible object storage, with no egress fees |

---

© 2026 Edurima. Private repository, all rights reserved.
