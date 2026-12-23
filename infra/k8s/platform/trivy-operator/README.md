# `infra/k8s/platform/trivy-operator`

## Purpose
Find known vulnerabilities in the images that are running in the cluster (#146, part of #3). CI already scans our own images before they are pushed (`images.yml`, which fails on fixable HIGH and CRITICAL findings). Two gaps remain:
- New CVEs are published every day for images that are already running.
- Third-party images (Postgres, Valkey, Argo CD, Grafana, ...) are not built by our CI.

The Trivy Operator closes both gaps. It scans every running workload's image and stores the result next to the workload. It rescans every image daily and raises an alert when a running image has a fixable CRITICAL vulnerability.

## Features
- **Trivy Operator 0.37.0** (chart `aquasecurity/trivy-operator` 0.39.0), in its own `trivy-system` namespace under Pod Security `restricted`.
  - Both images are pinned by digest. The chart has no digest field, so the digest is written as `tag@sha256:...`.
  - Argo CD deploys it at wave 2 (`infra/argocd/apps/trivy-operator.yaml`), after the monitoring CRDs.
- **VulnerabilityReports** for every Pod, ReplicaSet, StatefulSet, DaemonSet, Job and CronJob in every namespace. Each report sits in the workload's namespace.
- **Only actionable findings:** HIGH and CRITICAL with a fix available (`ignoreUnfixed`). For each finding, the fix is to rebuild or bump the image.
- **Small footprint** for one node (#5):
  - A built-in Trivy server keeps the vulnerability database once, on a 5 Gi volume. Scan jobs ask it instead of each downloading the database.
  - At most 2 scan jobs run at a time, with a 10-minute timeout.
- **Daily rescans:** reports expire after 24 hours (`scannerReportTTL`), so images are rescanned against the latest database.
- **Private images:** the scan jobs reuse each workload's own `imagePullSecrets` (for example `ghcr`) to pull our images.
- **Scanners turned off:**
  - Config audit and RBAC assessment: Kyverno (#145, #148) enforces our rules at admission, which is stronger.
  - Infra assessment and compliance: they need node-collector pods with host mounts, which `restricted` forbids.
  - Exposed secrets: our images come only from this repository, which GitHub secret scanning covers.
  - SBOM generation: `images.yml` attaches a signed SBOM (#148).
- **Metrics and alert:** Prometheus (#116) scrapes the operator through its ServiceMonitor. It exports one series per image and severity; per-CVE series are off to keep cardinality low. The rule `CriticalVulnerabilityInRunningImage` is in `infra/k8s/platform/monitoring/alerts-trivy.yaml`.

## Using it
- **List the findings in a namespace:**
  ```bash
  kubectl -n prod get vulnerabilityreports -o wide
  ```
- **Read one report**, with CVE ids, packages and the fixed versions:
  ```bash
  kubectl -n prod get vulnerabilityreport <name> -o yaml
  ```
- **Overview in Grafana:** use **Explore** with `sum by (namespace, image_repository, severity) (trivy_image_vulnerabilities)`.
- **Rescan now** (for example, after a fix): delete the report. The operator scans the workload again.
  ```bash
  kubectl -n prod delete vulnerabilityreport <name>
  ```

## Alerts

### CriticalVulnerabilityInRunningImage
A running image has at least one fixable CRITICAL vulnerability (critical). The alert stays on until the image is replaced.
1. Find the report: `kubectl -n <namespace> get vulnerabilityreports -o wide`. Open it to see the CVE, the package and the fixed version.
2. Fix it, depending on whose image it is:
   - **Our image** (`edurima-api`, `edurima-web`): rebuild it. Run `images.yml` by hand (it runs `apt-get upgrade`), or bump the dependency in the lock file. Then merge. CD deploys the new image to staging; tag a release for prod.
   - **A third-party image:** bump its pinned tag and digest in that component's values (for example `infra/k8s/platform/valkey/valkey.yaml`), then merge.
3. If no fixed image exists yet, decide whether the CVE matters in our setup, and record the decision in the incident log (`docs/runbooks/incident-response.md`). Then silence the alert in Alertmanager until a fix ships.

## Network policies

`network-policies.yaml` (#299) denies every incoming connection, then allows
pods of this namespace (scan jobs to the built-in Trivy server) and Prometheus
from `monitoring` (operator metrics). Egress stays open: the operator
downloads the vulnerability database and image layers.

## Tests
- **CI, chart job:** renders the chart with these values from the pinned archive (checksum verified). kubeconform validates it with `-strict`.
- **CI, argocd-root job:** `infra/argocd/tests/root-test.sh` deploys the whole platform on k3s through Argo CD. It then waits for a VulnerabilityReport for Valkey in `staging`, checks that Prometheus scrapes the operator, and checks that the alert rule is loaded.
