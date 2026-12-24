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
- **Security alerts** (`alerts-security.yaml`, #154): password guessing, wrong second-factor codes, forged webhooks, and staff sign-ins from a new country.
- **Uptime alerts and Alertmanager routes** (`alerts-uptime.yaml`, `values.yaml`): Telegram for alerts, an external heartbeat for Watchdog; see `../uptime/README.md` (includes the owner steps for the Telegram bot).
- **Platform metrics** (`monitors-platform.yaml`, #300): ServiceMonitors for cert-manager and the Argo CD application controller, PodMonitors for the Postgres instances (CloudNativePG exporter, port 9187) and Valkey (redis_exporter sidecar, port 9121) in `staging` and `prod`. They live here because the monitoring CRDs do not exist when Argo CD and cert-manager are bootstrapped. Each target's NetworkPolicy lets in only Prometheus from `monitoring`. Alerts are in `alerts-platform.yaml`; see [Alerts](#alerts).
- **Loki data source** (`datasource-loki.yaml`): logs in Grafana Explore; see `../logging/README.md`.
- **Dashboard "Edurima API"** (`dashboard-api.yaml`): requests per second by status, 5xx ratio, p50/p95/p99 latency, slowest and busiest routes, and pods up. Choose prod or staging at the top.
- **Dashboard "Edurima operations"** (`dashboard-operations.yaml`, #118): InstaPay payments waiting for review, orders by status, queue depth and age, reminder emails, job failures, and database connections against the limit. Most of it comes from the worker, which serves metrics on port 9100; a PodMonitor scrapes it because it has no Service.
- **Worker alerts** (`alerts-worker.yaml`, #118): the site looks healthy when the worker stops, so these are the only warning.
- **Upstream dashboards** (`dashboard-cnpg.yaml`, `dashboard-argocd.yaml`, #300): see [Dashboards](#dashboards).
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

## Dashboards
The CloudNativePG and Argo CD dashboards are the projects' own, vendored as ConfigMaps so Grafana needs no internet at start. Do not edit them by hand. To upgrade one:
1. Download the new JSON. CloudNativePG: `https://grafana.com/api/dashboards/20417/revisions/<n>/download`. Argo CD: `examples/dashboard.json` at the new Argo CD tag.
2. Remove `__inputs`, `__requires` and `__elements`. Set `current` of the datasource variable to `{}`. In the CloudNativePG one, replace `${DS_EXPRESSION}` with `__expr__`.
3. Write the JSON on one line (`json.dumps(d, separators=(",", ":"))`) under the ConfigMap key, and update the version in the file header.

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

### LoginFailureSpike
Over 50 logins failed in 10 minutes (warning). Someone is guessing passwords. Rate limits already slow them down: 20 tries a minute per IP address and 5 per account.
1. On the **Edurima API** dashboard, check whether `/auth/login` traffic is still high.
2. In Cloudflare, open **Security → Events** and find the addresses. Block them, or turn on "Under Attack" mode if there are many.
3. If a real user's account was entered, follow `docs/runbooks/incident-response.md`.

### MfaFailureSpike
Over 8 wrong second-factor codes in 15 minutes (critical). The code step comes only after a correct password, so an admin or instructor password has probably leaked.
1. Ask every admin and instructor whether it was them, over a channel other than email.
2. If it was not, that person changes their password now. This signs out every other device.
3. Follow `docs/runbooks/incident-response.md`.

### PaymentNeedsAttention
Money arrived, or went back, and the platform could not finish the order alone (critical). Find it: search the worker's log for `payment_needs_attention`; it has the order, the payment and the reason.

| Reason | What happened | What to do |
| --- | --- | --- |
| `not_deliverable` | Paid after the hold ended and a group is full | Write to the student: another group, or refund in the Paymob dashboard |
| `paid_twice` | A second payment for a paid order | Refund the second payment |
| `wrong_amount` | The amount is not the order's | Compare both in the dashboard; it may be an attack |
| `unknown_order` | No order of ours has this reference | A payment link made in the dashboard, or a lost order |
| `reversed` | Refunded or cancelled in the dashboard | Decide if the student keeps the course, and remove them if not |

### WebhookRejected
Over 5 webhook calls with a missing or wrong secret in 10 minutes (warning).
1. If a lecture is running, our own secret may differ on the two sides: `JITSI_WEBHOOK_SECRET` must be the same in `jitsi-secrets` and in the api's Secret. Until then no attendance is recorded. For `paymob`, `PAYMOB_HMAC_SECRET` must equal the HMAC in the Paymob dashboard. Until then paid orders are not confirmed.
2. Otherwise someone is probing the endpoint. The calls are refused and change nothing. Block the address in Cloudflare.

### StaffLoginNewCountry
An admin or instructor signed in, second factor included, from a country that account had not used before (warning).
1. The api log has the account and country: search Loki for `staff_new_location`.
2. Ask that person. If they are travelling, nothing else is needed: the country is now known.
3. If it was not them, reset their password and MFA, then follow `docs/runbooks/incident-response.md`.

### Security alerts: what is not covered
Cloudflare WAF blocks never reach the cluster, so Prometheus cannot count them. They need a notification in the Cloudflare account, once the domain is there (#142).

### WorkerDown
Prometheus has not reached a production worker for 5 minutes (critical). No email, lecture reminder or seat release happens. Jobs are kept in Postgres and run once the worker is back, but a late reminder is of no use.
1. Run `kubectl -n prod get pods -l app.kubernetes.io/name=worker`, then `kubectl -n prod logs deploy/worker`.
2. If it is running, check the `worker` target in Prometheus and the `allow-prometheus-scrape` NetworkPolicy.
3. If a lecture starts within the hour, message the students yourself.

### JobQueueStuck
The oldest due job has waited over 10 minutes (warning).
1. On **Edurima operations**, look at **Slowest jobs** and **Job attempts by result**. A slow mail server is the usual cause.
2. If jobs run but the queue still grows, raise `replicaCount` in the worker's values.

### JobsGivenUp
A job used up its retries (warning). It will not run again on its own. The alert clears 24 hours after the last one.
1. Find it: `select kind, last_error, updated_at from jobs where status = 'dead' order by updated_at desc;`
2. Fix the cause, then queue it again: `update jobs set status = 'queued', attempts = 0, run_at = now() where id = '<id>';`

### LectureRemindersStopped
The task that queues reminder emails has not succeeded for 15 minutes (critical).
1. Search the worker's logs for `periodic_task_failed` with `cohorts.session_reminders`.
2. If a lecture starts within the hour, message the students yourself.

### EdurimaCacheDegraded
The api could not reach Valkey for 5 minutes (warning). It keeps serving: caches miss, and rate limits count per api pod instead of across all pods. Readiness does not depend on Valkey, so no pod leaves the load balancer.
1. Check the `valkey` pod in the namespace: `kubectl -n <ns> get pods -l app.kubernetes.io/name=valkey`.
2. Look at its events and last termination reason (OOMKilled, evicted).
3. Once Valkey is back, the alert clears on its own; no restart of the api is needed.

### CertManagerDown
Prometheus has had no cert-manager metrics for 15 minutes (warning). Certificate renewals still run, but nobody sees them fail.
1. Run `kubectl -n cert-manager get pods`. Is the controller running?
2. If it runs, check **Status → Targets** in Prometheus for the `cert-manager` job.

### CertificateNotReady
A Certificate has not been ready for 30 minutes (warning). `CertificateExpiringSoon` (critical) means renewal has failed for over two weeks and the certificate expires in under 14 days.
1. Run `kubectl describe certificate -n <ns> <name>`, then the newest CertificateRequest and Order in that namespace.
2. DNS-01 errors usually mean the Cloudflare token expired or lost its Zone DNS edit permission. See `../cert-manager/README.md`.
3. Let's Encrypt rate limits show in the Order's events: wait, do not delete and recreate in a loop.

### PostgresInstanceDown
A Postgres instance has not answered a scrape for 5 minutes (critical).
1. Run `kubectl -n <env> get cluster,pods -l cnpg.io/cluster`. Is the pod running? Did a failover happen?
2. If the pod runs, check the NetworkPolicy `allow-postgres-clients` (port 9187 from Prometheus).
3. Follow `../cloudnative-pg/README.md` for failover and recovery.

### PostgresReplicationLag
The replica is more than 30 seconds behind the primary for 5 minutes (warning). A failover now would lose those writes.
1. Check node disk and CPU: replay is slow when the disk is saturated.
2. Look for a long-running transaction or a big migration on the primary.
3. If the replica is stuck, CloudNativePG can rebuild it: delete the replica's pod and PVC, never the primary's.

### PostgresWALArchiveFailing
WAL archiving fails for 10 minutes (critical). Point-in-time recovery stops working, and WAL piles up on the volume until the disk fills.
1. Read the instance logs: `kubectl -n <env> logs <pod> -c postgres | grep -i archive`.
2. Check the object storage credentials and bucket (backups, #64).

### ArgoAppDegraded
An Argo CD Application has been Degraded for 15 minutes (warning). `ArgoCDDown` means Prometheus has no Argo CD metrics at all.
1. Open the Application in Argo CD and find the unhealthy resource.
2. Read that workload's events and logs. If a deploy caused it, roll back (`docs/runbooks/deploy-and-rollback.md`).

### ArgoAppOutOfSync
An Application has not matched git for 30 minutes (warning): a sync fails, or someone changed the cluster by hand.
1. Open the Application's diff in Argo CD.
2. A failed sync shows its error under **Sync status**. Fix it in git.
3. A manual change is reverted by the next sync (self-heal). Make the change in git instead.

### ValkeyDown
Valkey has not answered for 5 minutes (warning). The api keeps serving on its per-pod memory fallback (see `EdurimaCacheDegraded`).
1. Run `kubectl -n <env> get pods -l app.kubernetes.io/name=valkey`, then read its events (OOMKilled, evicted).

### ValkeyMemoryHigh
Valkey has used over 90% of `maxmemory` (192 MB) for 15 minutes (warning). Keys are being evicted (LRU), so caches miss more and rate-limit counters can reset early.
1. Look at the key count and memory by key prefix: `kubectl -n <env> exec deploy/valkey -c valkey -- valkey-cli --bigkeys`.
2. If the growth is real traffic, raise `maxmemory` and the memory limit together in `../valkey/valkey.yaml`.

### VideobridgeDown
Prometheus has not reached the production videobridge for 3 minutes (critical). Live lectures have no sound or video.
1. Run `kubectl -n jitsi get pods`. Look at the events of `jitsi-jvb`: evicted, OOMKilled, or not able to log in to Prosody.
2. Tell the instructor. They follow the fallback in `docs/runbooks/live-session.md`.

### VideobridgeOverloaded
The bridge has reported over 80% stress for 3 minutes (warning). Video quality is about to drop.
1. Ask the instructor to have students turn cameras off. That helps at once.
2. Check node CPU. Stop staging or a running scan if it uses CPU.
3. If this happens at a normal class size, Jitsi needs its own server (`infra/README.md`, CPU budget).

### VideobridgePacketLoss
Over 5% of packets were lost across all participants for 5 minutes (warning). Sound breaks up.
1. If `VideobridgeOverloaded` fires too, handle that first.
2. Otherwise the server's network is the likely cause. Check outbound traffic on the node dashboard and the provider's status page.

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
- **CI, chart job, alert rules:** `tests/rules-test.sh` replays a brute-force attack, guessed codes, forged webhooks and normal use against `alerts-security.yaml`, and a stopped worker and a stuck queue against `alerts-worker.yaml`, with promtool, and checks which alerts fire.
- **CI, argocd-root job:** `infra/argocd/tests/root-test.sh` deploys the whole platform on k3s through Argo CD, including this stack. A stand-in api pod in `staging` serves metrics on a port named `metrics`. The test then proves four things:
  - Prometheus scrapes that pod through a ServiceMonitor and the NetworkPolicy.
  - The `EdurimaApiDown` rule is loaded.
  - Grafana is running.
  - The dashboard exists.
  - Prometheus scrapes cert-manager, Argo CD, Postgres and Valkey; every platform alert rule is loaded; the upstream dashboards exist (#300).
- **api:** `test_metrics_port_moves_metrics_off_the_public_listener`. With `METRICS_PORT` set, `/metrics` returns 404 on the public app and is served on the internal port.

## Not yet
- Email alert route: after Brevo SMTP (#108).
- Postgres backup-age alert: with the backups (#64).
