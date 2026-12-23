# `infra`

## Purpose
Everything that runs Edurima on Kubernetes, kept in git so every change is a reviewed commit (GitOps with Argo CD).

## Layout
```
infra/
├── argocd/               root app-of-apps and its Applications (GitOps) (#56, #57)
├── oci/                   Oracle Cloud helpers: A1 launch retry script (#2)
└── k8s/
    ├── charts/app/        Shared Helm chart for api, worker and web (#58)
    ├── platform/
    │   ├── argocd/         Argo CD install, values and sealed secrets (#56)
    │   ├── cert-manager/   Let's Encrypt certificates via Cloudflare DNS-01 (#53)
    │   ├── cloudnative-pg/ Postgres operator and clusters per environment (#63)
    │   ├── kyverno/       Admission policies and Kyverno values (#145)
    │   ├── monitoring/    Prometheus, Grafana, Alertmanager, alerts and dashboards (#116)
    │   ├── namespaces/    staging and prod: Pod Security, quotas, network policies (#55, #144)
    │   ├── sealed-secrets/ Encrypted secrets in git, seal and key backup scripts (#54)
    │   ├── trivy-operator/ Vulnerability reports for running images (#146)
    │   ├── logging/        Loki and Alloy: central logs, 14 days (#117)
    │   ├── uptime/         Public URL probes; alert routing to Telegram (#119)
    │   ├── jitsi/          Jitsi Meet for live lectures, token-only (#173)
    │   └── valkey/        Cache and rate-limit store per environment (#134)
    ├── scripts/           CI helpers: CD image pin (#62)
    ├── tests/lib-k3s.sh   Throwaway k3s for cluster tests
    └── values/
        ├── staging/       One values file per component
        └── prod/
```

Coming: Terraform for Oracle Cloud and Cloudflare (#48-#51).

Deploys: merge to `main` reaches staging by itself; a `vX.Y.Z` tag promotes to prod ([runbook](../docs/runbooks/deploy-and-rollback.md), #62).

## Rules
- Provider-neutral: only the Kubernetes API, Helm and OCI images (see `docs/architecture/scalability.md`).
- No secrets in this folder: Sealed Secrets only (#54).
- `tenant_id` and every other app rule live in the apps; infra only runs them.

## How to test
See [`k8s/charts/app/README.md`](k8s/charts/app/README.md#how-to-test).
