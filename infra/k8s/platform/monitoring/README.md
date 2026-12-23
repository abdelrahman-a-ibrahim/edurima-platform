# `infra/k8s/platform/monitoring`

## Purpose
Metrics, dashboards and alerts for the cluster and the Edurima app (#116). Prometheus collects numbers from every component. Grafana shows them, and Alertmanager sends alerts when something breaks. The question "is the site healthy right now?" gets an answer in one place, before a student reports a problem.

## Features
- **kube-prometheus-stack 96.9.3** (chart `prometheus-community/kube-prometheus-stack`), in the `monitoring` namespace. The release is `kps`, so names are short: `kps-prometheus`, `kps-grafana`, `kps-alertmanager`. It contains:
  - Prometheus v3, with the Prometheus Operator.
  - Alertmanager.
  - Grafana 13.
  - kube-state-metrics (object state: pods, deployments, PVCs).
  - node-exporter (node CPU, memory, disk).
- **Pinned images:** every image is pinned by digest (`values.yaml`). The distroless variants are used where they exist.
- **Small footprint** for one node (#5):
  - Every container has requests and a memory limit, and no CPU limit.
  - Prometheus keeps 15 days of data, capped at 8 GB on a 10 Gi volume. Old data is deleted before the disk fills.
- **k3s-aware:** the scheduler, controller manager, proxy and etcd run inside the k3s process, and nothing can scrape them. Their scrape jobs and alerts are off. Without this, their "target down" alerts would fire forever.
- **Discovery across namespaces:** Prometheus loads every ServiceMonitor, PodMonitor and PrometheusRule in the cluster, not only the ones from this release.
- **App metrics, kept private:**
  - The api serves `/metrics` on a separate port, `METRICS_PORT=9100`. The public port 8000 does not serve `/metrics` at all, so the ingress cannot expose it.
  - The app chart opens that port and creates a ServiceMonitor when `metrics.enabled` and `metrics.serviceMonitor.enabled` are set. Both environments' api values set them.
  - The NetworkPolicy `allow-prometheus-scrape` (`infra/k8s/platform/namespaces/network-policies.yaml`) lets only Prometheus pods from `monitoring` reach that port.
- **Alerts for the api** (`alerts-api.yaml`): see [Alerts](#alerts). Vulnerability alerts (`alerts-trivy.yaml`) are explained in `../trivy-operator/README.md`.
- **Uptime alerts and Alertmanager routes** (`alerts-uptime.yaml`, `values.yaml`): Telegram for alerts, an external heartbeat for Watchdog; see `../uptime/README.md` (includes the owner steps for the Telegram bot).
- **Loki data source** (`datasource-loki.yaml`): logs in Grafana Explore; see `../logging/README.md`.
- **Dashboard "Edurima API"** (`dashboard-api.yaml`): requests per second by status, 5xx ratio, p50/p95/p99 latency, slowest and busiest routes, and pods up. Choose prod or staging at the top.
- **Grafana as code:**
  - No volume: dashboards are ConfigMaps labelled `grafana_dashboard: "1"`, in any namespace.
  - The Prometheus data source is provisioned by the chart.
  - A new pod rebuilds the same Grafana from git.
  - Sign-up, anonymous access, Gravatar and update checks are off. Cookies are `Secure`.
- **Pod Security:** this is the only namespace with `enforce: privileged`. node-exporter must read the host: it uses hostNetwork, hostPID and a read-only mount of `/`. Every other pod here still runs as non-root with all capabilities dropped. `restricted` stays as warn/audit, so a new violation shows up.

## Install
Argo CD deploys it from `infra/argocd/apps/monitoring.yaml` (wave 1), together with its CRDs. One step must come first, because Argo CD cannot create a secret:

### Grafana admin login (owner action, before the root Application)
Grafana does not start without this Secret. Until it exists, the `monitoring` Application stays Progressing, and waves 2 and 3 wait for it.

The password is a secret: never paste it in chat, an issue or a commit.

1. Create a strong password in your password manager, for example 32 random characters.
2. Open `.secrets/grafana.env` (git-ignored) in an editor and write two lines:
   ```
   admin-user=<choose a login name, not "admin">
   admin-password=<the password>
   ```
3. Seal it:
   ```bash
   make seal NS=monitoring NAME=grafana-admin ENV=.secrets/grafana.env \
     OUT=infra/k8s/platform/monitoring/grafana-admin.sealed.yaml
   ```
4. Commit only the `.sealed.yaml` file, then delete `.secrets/grafana.env`.

### Cloudflare Access for `grafana.edurima.com` (owner action)
Grafana's own login is the second lock. The first lock is Cloudflare Access, so the login page is not public:

1. In Cloudflare Zero Trust, open **Access → Applications → Add an application → Self-hosted**.
2. Application domain: `grafana.edurima.com`.
3. Policy: **Allow**, with an **Emails** rule listing only the people who run the platform.
4. Add a DNS record `grafana` that points to the cluster, proxied (orange cloud), like the other hosts.

cert-manager issues the certificate (`grafana-tls`) through the `letsencrypt` ClusterIssuer.

## Using it
- **Open Grafana:** go to `https://grafana.edurima.com`, pass Cloudflare Access, and sign in with the sealed admin login. Open the **Edurima API** dashboard, or the built-in **Kubernetes / Compute Resources** dashboards.
- **Without the ingress** (debugging):
  ```bash
  kubectl -n monitoring port-forward svc/kps-grafana 3001:80
  kubectl -n monitoring port-forward svc/kps-prometheus 9090:9090
  ```
  Use any local port that is free. Ports 3000 and 8000 are usually taken by the local web and api.
- **Scrape a new component:** in its chart, open a port named `metrics` and add a ServiceMonitor (or PodMonitor). Prometheus finds it in any namespace. In `staging` and `prod`, also allow the port in a NetworkPolicy, like `allow-prometheus-scrape`.
- **Add an alert:** add a rule to `alerts-<area>.yaml` (a `PrometheusRule`). The operator's admission webhook rejects a broken rule, so the Argo CD sync fails instead of the rule quietly not loading. Give every alert a `severity` (`critical` or `warning`) and a `runbook_url` to a section below.
- **Change a dashboard:** edit it in Grafana, then **Export → JSON**. Paste the JSON into the ConfigMap and commit it. Changes made only in Grafana disappear when its pod restarts.

## Alerts
Critical and warning alerts go to Telegram once the `alertmanager-notify` Secret is sealed (see `../uptime/README.md`). They also show in Alertmanager and in Grafana (**Alerting → Alert rules**). The thresholds suit launch traffic: tune them after the first cohort.

### EdurimaApiDown
No api pod in an environment answered a scrape for 5 minutes (critical).
1. Run `kubectl -n <env> get pods -l app.kubernetes.io/name=api`. Are the pods running and ready?
2. If they are running, check the scrape path: the `metrics` port, the ServiceMonitor, and the NetworkPolicy `allow-prometheus-scrape`. Prometheus shows the error under **Status → Targets**.
3. If they are not running, follow `docs/runbooks/deploy-and-rollback.md`.

### EdurimaApiHighErrorRate
Over 5% of api requests failed with a 5xx error for 10 minutes, with real traffic (critical).
1. On the dashboard, find the route with the errors.
2. Read that route's api logs: `kubectl -n <env> logs deploy/api`. Search by the `X-Request-ID` of a failed request.
3. If a deploy caused it, roll back (`docs/runbooks/deploy-and-rollback.md`).

### EdurimaApiSlow
The api's 95th percentile latency was over one second for 15 minutes (warning).
1. On the dashboard, look at **Slowest routes (p95)**.
2. Check database load: CloudNativePG pods, PgBouncer, and slow queries.
3. Check node CPU and memory on **Kubernetes / Compute Resources / Node**.

### EdurimaAccountSharingBurst
More than 10 student logins were flagged for account sharing in one hour (warning). Either a course login is being passed around, or the detection rule has a false positive. Look at the flagged accounts in the admin audit log before contacting anyone.

### EdurimaCacheDegraded
The api could not reach Valkey for 5 minutes (warning). It keeps serving: caches miss, and rate limits count per api pod instead of across all pods. Readiness does not depend on Valkey, so no pod leaves the load balancer.
1. Check the `valkey` pod in the namespace: `kubectl -n <ns> get pods -l app.kubernetes.io/name=valkey`.
2. Look at its events and last termination reason (OOMKilled, evicted).
3. Once Valkey is back, the alert clears on its own; no restart of the api is needed.

## Network policies

`network-policies.yaml` (#299) denies every incoming connection, then allows:

- pods of this namespace (Grafana, Prometheus, Alertmanager, Loki, Alloy,
  blackbox exporter) to talk to each other;
- Traefik (kube-system) to reach Grafana on port 3000;
- the API server to call the prometheus-operator admission webhook (port 10250).

Egress stays open: Prometheus scrapes every namespace and Alertmanager sends
notifications to the internet. A pod in staging or prod cannot read Loki,
open Grafana or silence alerts. Prometheus reaches other namespaces only where
their own policy allows it (`allow-prometheus-scrape`).

## Tests
- **CI, chart job:** renders kube-prometheus-stack with these values (from the pinned chart archive, checksum verified), plus the namespace, alerts and dashboard. kubeconform validates them strictly. CRD kinds are checked against the pinned community CRD schema catalog.
- **CI, argocd-root job:** `infra/argocd/tests/root-test.sh` deploys the whole platform on k3s through Argo CD, including this stack. A stand-in api pod in `staging` serves metrics on a port named `metrics`. The test then proves four things:
  - Prometheus scrapes that pod through a ServiceMonitor and the NetworkPolicy.
  - The `EdurimaApiDown` rule is loaded.
  - Grafana is running.
  - The dashboard exists.
- **api:** `test_metrics_port_moves_metrics_off_the_public_listener`. With `METRICS_PORT` set, `/metrics` returns 404 on the public app and is served on the internal port.

## Not yet
- Email alert route: after Brevo SMTP (#108).
- ServiceMonitors for cert-manager, CloudNativePG, Argo CD and Valkey, with their alerts (for example, certificate expiry and replication lag): a follow-up ticket.
