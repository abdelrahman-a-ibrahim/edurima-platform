# Logging: Loki and Alloy (#117)

Central logs for every pod, searchable in Grafana, kept for 14 days.

## Purpose

When a learner reports "the payment page failed", an operator takes the
`X-Request-ID` from the response (or from the error page) and finds every log
line of that one request across the api and worker, without SSH or `kubectl logs`.

## Features

- **Loki 3.6.20** (chart `grafana/loki` 7.7.0) in one process (`SingleBinary`):
  chunks and TSDB index on a 10 GiB PVC, schema v13, **14-day retention** by
  the compactor. No gateway, no memcached, no canary: they pay off only at scale.
- **Grafana Alloy v1.23.0** (chart `grafana/alloy` 1.17.0) as a DaemonSet:
  tails `/var/log/pods` on its node and pushes to Loki. Alloy replaces
  Promtail, which Grafana deprecated (end of life March 2026).
- **Labels kept small:** `namespace`, `pod`, `container`, `app` and `level`.
- **Structured metadata:** `request_id` and `tenant_id` from the api's JSON
  logs. You can search them without parsing, and they are not labels: one value
  per request would blow up the index.
- **Grafana data source** `Loki` (uid `loki`), as code in
  `../monitoring/datasource-loki.yaml`.
- **Self-monitoring:** both charts create ServiceMonitors, so Prometheus scrapes
  Loki and Alloy.
- **Pinned images and no usage reports:** both images are pinned by digest, and
  usage reporting to Grafana Labs is off in both.

## Public interface

Grafana → Explore → data source **Loki**. Common queries:

```logql
# One request, everywhere it went (the main use, AC of #117)
{namespace="prod"} | request_id="0193f0c4-..."

# Errors from the api in the last hour
{namespace="prod", app="api", level="error"}

# One customer (tenant) on the platform
{namespace="prod", app="api"} | tenant_id="<tenant uuid>"

# Parse the JSON for any other field
{namespace="prod", app="api"} | json | path="/api/v1/checkout"
```

In-cluster push and query endpoint: `http://loki.monitoring.svc:3100`.

## Connections

- **Reads:** pod log files on each node (Alloy, read-only hostPath `/var/log`)
  and the Kubernetes API (Alloy discovers the pods on its own node).
- **Writes:** Loki's PVC (`storage-loki-0`).
- **Used by:** Grafana (`kps-grafana`), Prometheus (scrapes the metrics).
- **Deployed by:** Argo CD Application `logging` (wave 2, `infra/argocd/apps/logging.yaml`).

## Data

- Logs older than 14 days are deleted. The PVC is kept if the StatefulSet is
  deleted (`whenDeleted: Retain`).
- **Personal data:**
  - By convention, the api logs ids (user, tenant, job), not names, emails or tokens.
  - Security events (for example `account_sharing_suspected`) also log IP
    addresses and countries. That is why retention stays short (14 days).
  - Only operators reach Grafana.

## Config

| File | What it sets |
|---|---|
| `loki-values.yaml` | Mode, storage, schema, retention, resources |
| `alloy-values.yaml` | The pipeline (discovery, parsing, push), mounts, security context |

### Scaling up

1. More logs: raise `singleBinary.persistence.size`. Loki's own metrics
   (`loki_ingester_*`) show the ingest rate.
2. Many nodes or many GiB a day:
   - Set `deploymentMode: SimpleScalable` and `loki.storage.type: s3`, pointing at R2 or AWS S3.
   - Keep the same schema (tsdb v13), so no re-index is needed.
   - Enable the caches.
3. Hard per-customer log isolation (LMS resale):
   - Set `loki.auth_enabled: true`.
   - Send `X-Scope-OrgID` per tenant from Alloy (`loki.write` → `tenant_id`).

### Security

- Alloy runs as root, because the kubelet's log files are root-owned with mode
  0640. All Linux capabilities are dropped: the owner bit is enough, and Alloy
  gets no DAC override. The root filesystem is read-only and `/var/log` is
  mounted read-only. This is why it runs in `monitoring` (Pod Security:
  privileged).
- Loki runs as UID 10001 with a read-only root filesystem. It is not exposed
  outside the cluster. Only Grafana, behind Cloudflare Access, queries it.

## Tests

- **CI** (`.github/workflows/infra.yml`):
  - Renders both charts from checksum-pinned archives.
  - Validates them with kubeconform.
- **End to end** (`infra/argocd/tests/root-test.sh`, section 5d):
  1. A pod in staging prints one JSON line in the api's format.
  2. The test waits until Loki returns that line for
     `{pod="log-probe", level="info"} | request_id="<id>"`.
