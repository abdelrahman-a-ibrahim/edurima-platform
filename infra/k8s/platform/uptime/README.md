# Uptime checks and alert routing (#119)

We must learn about an outage before students tell us.

## Purpose

Probe the public URLs every 20 seconds, and send any outage to a Telegram chat
within 2 minutes. Also page when the cluster itself is dead and cannot send
anything.

## Features

- **Blackbox exporter v0.30.0** (chart `prometheus-blackbox-exporter` 12.1.1)
  with one `Probe` per public URL:
  - `web`: `https://www.edurima.com/`
  - `api`: `https://api.edurima.com/readyz`. Readiness fails when Postgres or
    Valkey is down, so this probe catches more than the web page.
- **Probes go the student's way:** from inside the cluster out through public
  DNS and Cloudflare and back in. They catch DNS, Cloudflare, ingress,
  certificate and application failures.
- **Alerts** (`../monitoring/alerts-uptime.yaml`): `EndpointDown` (critical),
  `EndpointSlow` (warning) and `CertificateExpiringSoon` (warning).
- **Alertmanager routes** (`../monitoring/values.yaml`):
  - critical and warning go to Telegram;
  - `Watchdog` goes to an external heartbeat every minute;
  - info is dropped.
- **Outage timing:** probe 20s + `for: 1m` + `group_wait: 10s` ≈ 1.5 minutes
  to Telegram.

### Why the blackbox exporter, not Uptime Kuma

The ticket named Uptime Kuma. We chose the blackbox exporter because:

- **Checks are code:** Uptime Kuma keeps its checks in its own SQLite
  database, edited in a web UI. Probes here are code in git, reviewed in PRs,
  and back on a rebuilt cluster with no clicks.
- **One alert path:** Uptime Kuma would add a second alerting system with its
  own Telegram setup. Probes reuse Prometheus and Alertmanager: the same
  routing, silences and inhibition.
- **Less to run:** no extra database or UI to secure behind Cloudflare Access.

A public status page for students, which Uptime Kuma offers, can come later
from a hosted status page fed by the same probes.

### Why an external heartbeat

The probes and Alertmanager run on the cluster. If the node dies, nothing is
left to send an alert. The always-firing `Watchdog` alert solves this:

1. Alertmanager pings an outside service (for example healthchecks.io, free)
   every minute.
2. When the pings stop, that service messages the same Telegram chat.

This is the "dead man's switch".

## Public interface

- Grafana: Explore → Prometheus → `probe_success`, `probe_duration_seconds`.
- To add a URL, add one entry under `probe.targets` in `blackbox-values.yaml`.

## Connections

- **Scraped by:** Prometheus (Probe CRs, in the `monitoring` namespace).
- **Sends to:** Telegram Bot API and the heartbeat URL. Alertmanager reads
  both from the `alertmanager-notify` Secret.
- **Deployed by:** Argo CD Application `uptime` (wave 2). The rules and routes
  ship with the `monitoring` Application.

## Config: alert notifications (owner action)

Alertmanager starts without this Secret: sends fail, and Alertmanager logs the
failures. So a fresh cluster never waits for this step. Until you do it, no
alert reaches you.

Tokens are secrets: never paste them in chat, an issue or a commit.

1. **Create the Telegram bot.**
   1. In Telegram, open **@BotFather** and send `/newbot`.
   2. Choose a name, for example "Edurima Alerts".
   3. BotFather replies with a token. Save it in your password manager.
2. **Find the chat id.**
   1. Create a group (for example "Edurima Ops") and add the bot to it.
   2. Send any message in the group.
   3. Open `https://api.telegram.org/bot<token>/getUpdates` in your browser.
      Copy `chat.id`: a negative number for groups.
3. **Create the heartbeat check.**
   1. At healthchecks.io (free plan), create a check with period **1 minute**
      and grace **5 minutes**.
   2. Under Integrations, connect the same Telegram chat.
   3. Copy the check's ping URL.
4. **Write the env file.** Open `.secrets/alertmanager-notify.env` (git-ignored)
   in an editor and write:
   ```
   telegram-bot-token=<the token>
   telegram-chat-id=<the chat id>
   heartbeat-url=<the ping URL>
   ```
5. **Seal it:**
   ```bash
   make seal NS=monitoring NAME=alertmanager-notify ENV=.secrets/alertmanager-notify.env \
     OUT=infra/k8s/platform/monitoring/alertmanager-notify.sealed.yaml
   ```
6. **Commit and clean up.** Commit only the `.sealed.yaml`, then delete the env
   file. The `monitoring` Application applies it, and Alertmanager reads the
   files at the next send. No restart is needed.
7. **Test it:**
   ```bash
   kubectl -n monitoring port-forward svc/kps-alertmanager 9093:9093
   ```
   Then in another terminal:
   ```bash
   curl -XPOST localhost:9093/api/v2/alerts -H 'Content-Type: application/json' \
     -d '[{"labels":{"alertname":"TestAlert","severity":"critical"}}]'
   ```
   The message should reach the Telegram group in about 10 seconds.

Email can be added the same way once Brevo SMTP is set up (#108). Add an
`email_configs` receiver whose password comes from `auth_password_file`.

## Runbooks

### EndpointDown

A public URL has failed for over a minute.

1. Open the URL yourself.
2. Grafana → Explore → `probe_http_status_code{target="<target>"}`:
   - `0`: no connection (DNS, Cloudflare or the node).
   - `5xx`: the app.
3. For `api`, read the readiness detail:
   ```bash
   kubectl -n prod logs deploy/api | grep readyz
   ```
   Also check Postgres (`kubectl -n prod get cluster`) and Valkey.
4. Check the Cloudflare dashboard for an incident. Check
   `kubectl get nodes` and `kubectl -n prod get pods`.

### EndpointSlow

The probe has taken over 3 seconds for 10 minutes.

1. Check the Edurima API dashboard for p95 latency and saturation.
2. Check node CPU and memory (Kubernetes / Compute Resources).
3. If the app is fast but the probe is slow, the slowness is at Cloudflare or
   in DNS.

### CertificateExpiringSoon

The certificate students see expires in under 14 days.

1. Check renewal status:
   ```bash
   kubectl get certificates -A
   kubectl describe certificaterequest -n <ns>
   ```
2. The usual cause is the Cloudflare DNS-01 token (expired or lost
   permission). See `../cert-manager/README.md`.

## Tests

- **CI:** renders the chart from a checksum-pinned archive and validates it with
  kubeconform. `amtool check-config` and `amtool config routes test` were run
  on the rendered Alertmanager config when this was written.
- **End to end** (`infra/argocd/tests/root-test.sh`, section 5e):
  1. A test Probe of Grafana's health endpoint must succeed.
  2. The uptime rules must be loaded.
  3. Alertmanager's running config must hold the Telegram and heartbeat routes
     without the notify Secret.
