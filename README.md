# Edurima Platform

Edurima's own learning platform: recorded courses first, then live cohorts, hands-on labs, and later a multi-tenant LMS product. Edurima is tenant #1.

- **Plan:** https://claude.ai/artifact/MXquFnzpyPCbMB2cpgYYMb
- **First milestone:** recorded courses on sale **15 Feb 2027**, with pre-sale from 1 Feb.

## Stack

| Layer | Choice |
| --- | --- |
| API | FastAPI, SQLAlchemy 2, Alembic, Pydantic v2 (Python 3.12) |
| Web | Next.js (App Router, TypeScript), next-intl (EN/AR, RTL), Tailwind + shadcn/ui |
| Database | PostgreSQL 16, with `tenant_id` on every table |
| Video | Cloudflare R2, HLS (ffmpeg), signed URLs |
| Payments | Paymob adapter + manual InstaPay; Paddle later |
| Runtime | k3s on an Oracle Cloud Always Free ARM VM, deployed with Argo CD (GitOps) |
| CI | GitHub Actions → GHCR (multi-arch images) |
| Observability | Prometheus, Grafana, Loki, Uptime Kuma |

## Layout (planned)

```
apps/api                FastAPI service
apps/web                Next.js frontend
apps/temp-landing-page  TEMPORARY coming-soon page now live on edurima.com; deleted when apps/web launches
infra/                  Terraform (OCI, Cloudflare), k8s manifests / Helm, Argo CD apps
docs/                   ADRs and runbooks
```

## Labels

The `phase:*` labels map tickets to roadmap phases:

- `phase:1-launch`: recorded courses, live by 15 Feb 2027
- `phase:2-live-cohorts`: live workshops and cohorts, Mar–Apr 2027
- `phase:3-labs`: hands-on Kubernetes labs, H2 2027
- `phase:4-lms-product`: multi-tenant LMS for other academies, 2028
