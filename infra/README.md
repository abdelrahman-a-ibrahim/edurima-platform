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
    │   ├── cloudflared/    Cloudflare Tunnel: no open web port on the server (#142)
    │   ├── cloudnative-pg/ Postgres operator and clusters per environment (#63)
    │   ├── kyverno/       Admission policies and Kyverno values (#145)
    │   ├── monitoring/    Prometheus, Grafana, Alertmanager, alerts and dashboards (#116)
    │   ├── namespaces/    staging and prod: Pod Security, quotas, network policies (#55, #144)
    │   ├── sealed-secrets/ Encrypted secrets in git, seal and key backup scripts (#54)
    │   ├── trivy-operator/ Vulnerability reports for running images (#146)
    │   ├── logging/        Loki and Alloy: central logs, 14 days (#117)
    │   ├── uptime/         Public URL probes; alert routing to Telegram (#119)
    │   ├── jitsi/          Jitsi Meet for live lectures, token-only (#173)
    │   ├── clamav/        Antivirus for uploaded files (#152)
    │   └── valkey/        Cache and rate-limit store per environment (#134)
    ├── scripts/           CI helpers: CD image pin (#62)
    ├── tests/lib-k3s.sh   Throwaway k3s for cluster tests
    └── values/
        ├── staging/       One values file per component
        └── prod/
```

Coming: Terraform for Oracle Cloud and Cloudflare (#48-#51).

Deploys: merge to `main` reaches staging by itself; a `vX.Y.Z` tag promotes to prod ([runbook](../docs/runbooks/deploy-and-rollback.md), #62).

## CPU and memory budget
The launch node has 2 OCPU and 12 GB (`docs/runbooks/oracle-cloud-setup.md`). A pod whose requests do not fit stays Pending, so all CPU requests together must stay under 2000m (#298). The root test adds them up and fails above that; its log prints the exact numbers per tier.

| Tier ([priority class](k8s/platform/namespaces/README.md)) | CPU requested | Main users |
| --- | --- | --- |
| Critical | ~650m | prod api and web (2 pods each, 100m), Postgres (2 x 100m), PgBouncer (2 x 25m) |
| Platform (default) | ~850m | JVB 200m, other Jitsi 80m, Argo CD, Kyverno, Prometheus, Valkey, ClamAV 20m, worker |
| Best effort | ~250m | staging, Loki, Alloy, Grafana, Trivy |
| Kubernetes itself | ~200m | CoreDNS, metrics-server |

- **Requests decide who gets CPU when it is busy**, in proportion. There are no CPU limits, so any pod may use idle CPU.
- **Little room is left.** An extra api or web pod (autoscaler, rolling update) pushes out best-effort pods, staging first. They return when there is room.
- **Requests cannot create CPU.** The JVB is guaranteed about 0.2 of a core. If a 50-student lecture needs more while the site is busy, video quality drops. The load test in #302 decides whether Jitsi needs its own server or a bigger node ("Plan B" in the Oracle runbook).
- **ClamAV is the biggest single memory user** (about 1 GiB, all virus signatures live in memory), so staging and prod share one (#152).
- Adding a component: give it requests, choose its class, and check the total in the root test log.

## Rules
- Provider-neutral: only the Kubernetes API, Helm and OCI images (see `docs/architecture/scalability.md`).
- No secrets in this folder: Sealed Secrets only (#54).
- `tenant_id` and every other app rule live in the apps; infra only runs them.

## How to test
See [`k8s/charts/app/README.md`](k8s/charts/app/README.md#how-to-test).
