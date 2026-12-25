# infra/argocd: GitOps Applications (app-of-apps)

Argo CD (#56) runs the whole cluster from this folder. One root Application
(`root.yaml`) deploys every file in `apps/`, and each of those deploys one
piece of the platform or of the Edurima app (#57).

`on-demand/` is outside the root: those Applications are started and stopped
by hand: `jitsi-staging` (#301), and `cloudflared` (#142) until its secret exists.

## Bootstrap (once per cluster)

1. Install Argo CD: [`infra/k8s/platform/argocd/README.md`](../k8s/platform/argocd/README.md).
2. Apply the root Application. This is the only manual `kubectl apply`:

   ```bash
   kubectl apply -f infra/argocd/root.yaml
   ```

3. Watch it converge:

   ```bash
   kubectl -n argocd get applications -w
   ```

From then on every change goes through git: merge to `main`, and Argo CD
syncs within about 3 minutes.

## Sync waves

Child Applications carry `argocd.argoproj.io/sync-wave`. The root starts a
wave only when every Application of the previous wave is Healthy. Argo CD v3
needs a health check for `Application` to do this; it is in
`configs.cm` of [`values.yaml`](../k8s/platform/argocd/values.yaml).

| Wave | Application | Deploys | Project |
| ---- | ----------- | ------- | ------- |
| -1 | `projects.yaml` | AppProjects `platform` and `edurima` | (root) |
| 0 | `argocd` | Argo CD itself (chart, namespace, sealed Secrets) | platform |
| 0 | `sealed-secrets` | Sealed Secrets controller (kube-system) | platform |
| 0 | `namespaces` | staging and prod namespaces, quotas, limit ranges | platform |
| 1 | `netpol-staging`, `netpol-prod` | default-deny NetworkPolicies | platform |
| 1 | `cert-manager` | cert-manager chart, namespace, Cloudflare token | platform |
| 1 | `cnpg` | CloudNativePG operator | platform |
| 1 | `kyverno` | Kyverno engine | platform |
| 1 | `monitoring` | kube-prometheus-stack, Grafana admin (sealed), alerts, dashboards (#116) | platform |
| 2 | `kyverno-policies` | Kyverno policies (#145, #148) | platform |
| 2 | `postgres-staging`, `postgres-prod` | Postgres Cluster, PgBouncer Pooler, NetworkPolicies | platform |
| 2 | `valkey-staging`, `valkey-prod` | Valkey | platform |
| 2 | `clamav` | ClamAV: scans files uploaded by students (#152) | platform |
| 2 | `trivy-operator` | Trivy Operator: vulnerability reports for running images (#146) | platform |
| 2 | `uptime` | Blackbox exporter probes of the public URLs (#119) | platform |
| 2 | `jitsi` | Jitsi Meet for live lectures, token-only rooms (#173) | platform |
| 2 | `logging` | Loki (14-day log store) and Alloy (log shipper DaemonSet) (#117) | platform |
| 3 | `cert-manager-issuers` | Let's Encrypt ClusterIssuers | platform |
| 3 | `{staging,prod}-{api,worker,transcoder,web}` | the app chart with `values/<env>/<component>.yaml` | edurima |

## Projects (least privilege)

- **platform**: cluster services. It may create cluster-wide resources, in
  any namespace, from this repo and the pinned chart repositories only.
- **edurima**: the app. It covers namespaced resources in `staging` and
  `prod` only, from this repo only. It may never create quotas, limit
  ranges, NetworkPolicies or RBAC.

## Deletion safety

- The root and the platform Applications have no finalizer. Deleting the
  Application object leaves what it deployed running.
- The app Applications (`staging-*`, `prod-*`) are stateless. They carry
  the resources finalizer, so deleting one removes its Deployments.
- Both Postgres `Cluster` objects carry
  `argocd.argoproj.io/sync-options: Prune=false,Delete=false`. Argo CD never
  deletes a database, even if its file leaves git.

## Adding a component

1. Add `apps/<name>.yaml` with a project, a sync wave and the shared sync
   policy (automated, prune, selfHeal, retry).
2. If it pulls a new Helm repository, add that URL to the project's
   `sourceRepos` in `apps/projects.yaml`.
3. Run the test below.

## Test

`tests/root-test.sh` needs Docker. It bootstraps Argo CD on k3s and serves
this checkout from an in-cluster git server. It applies `root.yaml` and
waits until every platform Application is Synced and Healthy. It then
checks that the `edurima` project refuses `kube-system`. CI runs it in the
`argocd-root` job of `.github/workflows/infra.yml`.
