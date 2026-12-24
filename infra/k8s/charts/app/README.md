# `app` Helm chart

> Status: done (#58, #135). Argo CD installs it per component and environment (#57); CD pins `image.tag` and `image.digest` (#62, `infra/k8s/scripts/set-image.py`).

## Purpose
One chart for every Edurima component. The api, the worker and the web app share the same deployment shape, so one chart keeps them consistent across environments and clouds (any Kubernetes: k3s today, EKS/GKE/AKS later; see [`scalability.md`](../../../../docs/architecture/scalability.md)).

## Features
- Deployment with rolling updates (`maxUnavailable: 0`), startup, liveness and readiness probes, and a config checksum that rolls pods when settings change.
- Optional HorizontalPodAutoscaler on CPU and memory (#135): scales up by up to 2 pods a minute, down by 1 a minute after 5 quiet minutes. When on, the Deployment leaves `replicas` to it.
- PodDisruptionBudget (`maxUnavailable: 1`): node drains and k3s upgrades evict one pod at a time, and never hang on a single-replica component.
- Graceful shutdown: HTTP pods sleep 5 s in `preStop` (still serving) so Traefik and kube-proxy drop them before SIGTERM, then drain in-flight requests (uvicorn `--timeout-graceful-shutdown 20`) inside the 30 s grace period. The worker gets 60 s to finish its batch.
- Soft topology spread across nodes, so extra nodes later spread the replicas without any change.
- Optional Service and Ingress (Traefik, TLS from cert-manager).
- ConfigMap for plain settings; secrets only from existing Secrets (Sealed Secrets, #54).
- Own ServiceAccount with no API token.
- Pod Security Standards "restricted": non-root UID 10001, read-only root filesystem, all capabilities dropped, no privilege escalation, `RuntimeDefault` seccomp. Writable folders are `emptyDir` volumes.
- Optional migration Job (api): runs `alembic upgrade head` with the new image before every install and upgrade (Helm hook; Argo CD runs it as PreSync). A failed migration stops the rollout and the old pods keep serving.

## Public interface
Install one release per component and environment, named after the component (the name becomes the Service address, e.g. `http://api`):

```sh
helm template api infra/k8s/charts/app -f infra/k8s/values/prod/api.yaml --namespace prod
```

## Values

| Value | Default | Meaning |
| --- | --- | --- |
| `component` | `""` | Component name (api, worker, transcoder, web): container name and `app.kubernetes.io/component` label |
| `replicaCount` | `1` | Pod count when autoscaling is off |
| `autoscaling.enabled` | `false` | Create an HPA (prod api and web: on, 2-4 pods) |
| `autoscaling.minReplicas` / `maxReplicas` | `2` / `4` | Pod range |
| `autoscaling.targetCPUUtilizationPercentage` | `70` | Average CPU, as % of requests; empty to skip |
| `autoscaling.targetMemoryUtilizationPercentage` | `80` | Average memory, as % of requests; empty to skip |
| `autoscaling.scaleDownStabilizationSeconds` | `300` | Low-load time before a pod is removed |
| `podDisruptionBudget.enabled` | `true` | Create a PodDisruptionBudget |
| `podDisruptionBudget.maxUnavailable` | `1` | Pods that may be evicted at once |
| `topologySpread.enabled` | `true` | Prefer different nodes for replicas (soft) |
| `image.repository` | `""` | Image without tag, e.g. `ghcr.io/<owner>/edurima-api` |
| `image.tag` | `""` (required) | Commit SHA the image was built from |
| `image.digest` | `""` | Optional `sha256:…`; pins the exact image |
| `image.pullPolicy` | `IfNotPresent` | Kubernetes pull policy |
| `imagePullSecrets` | `[]` | Registry pull Secrets, e.g. `[{name: ghcr}]` |
| `command` / `args` | `[]` | Override the image's entrypoint (the worker runs `python -m edurima.worker`) |
| `containerPort` | `8000` | Port the app listens on; `0` for none |
| `env` | `{}` | Plain settings → ConfigMap → environment variables. Never secrets |
| `envFromSecrets` | `[]` | Existing Secrets whose keys become environment variables |
| `service.enabled` | `true` | Create a Service |
| `service.type` | `ClusterIP` | Service type |
| `service.port` | `80` | Service port (targets the container's `http` port) |
| `metrics.enabled` | `false` | Open a `metrics` container and Service port and set `METRICS_PORT` (#116). The ingress never routes to it |
| `metrics.port` | `9100` | Metrics port |
| `metrics.path` | `/metrics` | Metrics path |
| `metrics.serviceMonitor.enabled` | `false` | Create a ServiceMonitor (needs kube-prometheus-stack's CRDs and a Service) |
| `metrics.serviceMonitor.interval` / `scrapeTimeout` | `30s` / `10s` | Scrape timing |
| `ingress.enabled` | `false` | Create an Ingress |
| `ingress.className` | `traefik` | Ingress class (Traefik ships with k3s) |
| `ingress.annotations` | `{}` | e.g. `cert-manager.io/cluster-issuer: letsencrypt` |
| `ingress.hosts` | `[]` | Public hostnames, all routed to `/` |
| `ingress.tls` | `true` | Serve the hosts over TLS (certificate Secret `<release>-tls`) |
| `probes.{startup,liveness,readiness}.enabled` | `true` | Turn each probe on or off |
| `probes.*.path` | `/healthz`, `/healthz`, `/readyz` | HTTP path |
| `probes.*.periodSeconds` | `5`, `10`, `10` | Seconds between checks |
| `probes.*.timeoutSeconds` | `3` | Seconds before a check fails |
| `probes.*.failureThreshold` | `24`, `3`, `3` | Failures before acting (startup allows 2 minutes) |
| `preStopSleepSeconds` | `5` | Wait before SIGTERM so load balancers stop routing to the pod; `0` to skip. HTTP components only |
| `cronJob.enabled` | `false` | Render a CronJob instead of a Deployment (the video transcoder, #13) |
| `cronJob.schedule` / `cronJob.timeoutSeconds` | `*/5 * * * *` / `43200` | When a run starts, and when a stuck one is stopped. A run still working blocks the next start |
| `terminationGracePeriodSeconds` | `30` | From shutdown start to SIGKILL; must exceed the sleep plus the app's drain time (worker: `60`) |
| `priorityClassName` | empty (cluster default) | Eviction order: prod api and web are `edurima-critical`, staging is `edurima-best-effort` (#298) |
| `resources` | 100m CPU / 256Mi requested, 512Mi memory limit | No CPU limit on purpose (throttling hurts latency) |
| `serviceAccount.create` | `true` | Own ServiceAccount per release |
| `serviceAccount.name` | `""` | Existing account when `create` is false |
| `serviceAccount.automountToken` | `false` | Mount a Kubernetes API token (the apps never need one) |
| `podSecurityContext` | non-root 10001, `RuntimeDefault` seccomp | Pod security context |
| `securityContext` | read-only root, drop ALL, no escalation | Container security context |
| `writableDirs` | `[/tmp]` | Folders mounted as `emptyDir` on the read-only filesystem |
| `writableDirSizeLimit` | `256Mi` | Size limit of each writable folder |
| `migration.enabled` | `false` | Run the migration Job before installs and upgrades |
| `migration.command` | `[alembic, upgrade, head]` | Migration command |
| `migration.timeoutSeconds` | `600` | Job deadline |
| `podAnnotations` | `{}` | Extra pod annotations |
| `nodeSelector` / `tolerations` / `affinity` | empty | Scheduling |

## Connections
- Images: built and scanned by `.github/workflows/images.yml` (#61).
- Values: `infra/k8s/values/<env>/<component>.yaml`.
- Secrets: Sealed Secrets (#54); the api and worker read the `edurima-api` Secret.
- TLS: cert-manager `letsencrypt` ClusterIssuer (#53).
- Cache: the `valkey` Service in the same namespace (#134).
- Autoscaling metrics: metrics-server (bundled with k3s).
- Prometheus metrics: kube-prometheus-stack scrapes the `metrics` port through the ServiceMonitor (`infra/k8s/platform/monitoring`, #116).

## Data
None. The chart keeps no state; the database is CloudNativePG (#63).

## Configuration
Environment-specific settings live in the values files only. The web image reads every setting at runtime (`apps/web/src/lib/runtime-config.ts`), so staging and prod run the same image.

Known limit: staging (`staging.edurima.com`, `staging-api.edurima.com`) and prod share the cookie domain `.edurima.com`, because Cloudflare's free certificate covers only one subdomain level. Use a separate browser profile for staging, or logging in there replaces the prod session in that browser.

## How to test
`.github/workflows/infra.yml` renders every component for both environments and validates the manifests with kubeconform. Locally:

```sh
for env in staging prod; do for c in api worker transcoder web; do
  helm template $c infra/k8s/charts/app -f infra/k8s/values/$env/$c.yaml --namespace $env
done; done | kubeconform -strict -summary -kubernetes-version 1.33.0 -
```
