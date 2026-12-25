#!/usr/bin/env bash
# root-test.sh: prove the app-of-apps (#57) on a real k3s: a fresh cluster
# converges to the full stack by syncing the root Application.
#   1. Bootstrap exactly as the README: namespace, argocd-secret, chart.
#   2. A git server inside the cluster serves this checkout (the real repo
#      is private), with only the repository URL rewritten.
#   3. kubectl apply root.yaml; nothing else is applied by hand.
#   4. Every Application in infra/argocd/apps is created, and every
#      platform Application (waves -1 to 2) ends Synced and Healthy:
#      Argo CD, Sealed Secrets, namespaces, cert-manager, CloudNativePG,
#      Kyverno and its policies, Postgres and Valkey in both environments,
#      the monitoring stack (#116) and the Trivy Operator (#146).
#   5. Postgres staging is Ready, PgBouncer is up, the policies are active.
#      Prometheus scrapes a stand-in api metrics port through its
#      ServiceMonitor and NetworkPolicy; alert rules and Grafana are up.
#      Trivy writes a VulnerabilityReport for Valkey. Platform metrics
#      (cert-manager, Argo CD, Postgres, Valkey) are scraped (#300). The
#      platform namespaces refuse connections from other namespaces (#299).
#      Every pod has a priority class and the CPU requests fit the node (#298).
#   6. The "edurima" project refuses a deployment outside staging and prod.
# Wave 3 (app and issuers) is only checked for existence: the app images are
# private and signed, and the issuers wait for the sealed Cloudflare token.
# Usage (needs Docker and internet):  infra/argocd/tests/root-test.sh
set -euo pipefail

DIR="$(cd "$(dirname "$0")/.." && pwd)"
ROOT="$DIR/../.."
ARGO_DIR="$ROOT/infra/k8s/platform/argocd"
HELM_IMAGE="${HELM_IMAGE:-alpine/helm:3.19.0@sha256:aef9b56f64e866207d9591d0abd8f6d767b36aadd12edf68f8a719716d9d29c9}"
CHART_URL="https://github.com/argoproj/argo-helm/releases/download/argo-cd-10.20.13/argo-cd-10.20.13.tgz"
CHART_SHA256="189bfb67c3868610b188177e3d0d3849ffcf0241c390aef504a2609f4f3e9c9c"
ARGOCD_IMAGE=$(sed -n 's/^    tag: \(v.*\)/quay.io\/argoproj\/argocd:\1/p' "$ARGO_DIR/values.yaml")
REPO_URL="git@github.com:abdelrahman-a-ibrahim/edurima-platform.git"
LOCAL_URL="git://gitd.argocd.svc.cluster.local/r"
# shellcheck source=../../k8s/tests/lib-k3s.sh
source "$ROOT/infra/k8s/tests/lib-k3s.sh"

WORK=$(mktemp -d)
start_k3s
trap 'rm -rf "$WORK"; docker rm -f "$K3S_NAME" >/dev/null 2>&1 || true' EXIT

# ---------------------------------------------------------------------------
# 1. Bootstrap, as in infra/k8s/platform/argocd/README.md. A plain Secret
# stands in for the sealed argocd-secret.
# ---------------------------------------------------------------------------
k apply -f - < "$ARGO_DIR/namespace.yaml" >/dev/null
HASH=$(docker run --rm "$ARGOCD_IMAGE" argocd account bcrypt --password ci-only-password-1234)
k -n argocd create secret generic argocd-secret --from-literal=admin.password="$HASH" \
  --from-literal=server.secretkey="$(openssl rand -base64 32)" >/dev/null
curl -sSLo "$WORK/chart.tgz" "$CHART_URL"
echo "$CHART_SHA256  $WORK/chart.tgz" | sha256sum -c - >/dev/null || fail "chart checksum mismatch"
docker run --rm -v "$WORK:/w" -v "$ARGO_DIR:/v" "$HELM_IMAGE" \
  template argocd /w/chart.tgz -n argocd -f /v/values.yaml > "$WORK/argocd.yaml"
k apply --server-side -n argocd -f - < "$WORK/argocd.yaml" >/dev/null
k -n argocd rollout status deploy/argocd-repo-server --timeout=300s >/dev/null
k -n argocd rollout status statefulset/argocd-application-controller --timeout=300s >/dev/null
pass "Argo CD bootstrapped"

# ---------------------------------------------------------------------------
# 2. In-cluster git server with this checkout (tracked and new files, not
# ignored ones). The Argo CD image already ships git-daemon (Ubuntu git)
# and is already on the node, so no extra image is needed. Only the repository URL changes, in infra/argocd only.
# ---------------------------------------------------------------------------
mkdir "$WORK/repo"
(cd "$ROOT" && git ls-files -co --exclude-standard -z | tar --null -T - -c 2>/dev/null) | tar -x -C "$WORK/repo"
grep -rl "$REPO_URL" "$WORK/repo/infra/argocd" | xargs sed -i.bak "s|$REPO_URL|$LOCAL_URL|g"
find "$WORK/repo" -name '*.bak' -delete
# The test cluster has no ingress controller (Traefik is disabled), so an
# Ingress never gets an address and the argocd Application would stay
# Progressing, holding back wave 1. Only the served copy changes.
sed -i.bak '/^  ingress:$/,/^    enabled: true$/ s/enabled: true/enabled: false/' "$WORK/repo/infra/k8s/platform/argocd/values.yaml"
grep -A1 '^  ingress:$' "$WORK/repo/infra/k8s/platform/argocd/values.yaml" | grep -q 'enabled: false' || fail "could not disable the Argo CD Ingress in the test copy"
rm -f "$WORK/repo/infra/k8s/platform/argocd/values.yaml.bak"
# Same for the Grafana Ingress of the monitoring stack (#116).
sed -i.bak '/^  ingress:$/,/^    enabled: true$/ s/enabled: true/enabled: false/' "$WORK/repo/infra/k8s/platform/monitoring/values.yaml"
grep -A1 '^  ingress:$' "$WORK/repo/infra/k8s/platform/monitoring/values.yaml" | grep -q 'enabled: false' || fail "could not disable the Grafana Ingress in the test copy"
rm -f "$WORK/repo/infra/k8s/platform/monitoring/values.yaml.bak"
# Same for the Jitsi web Ingress (#173).
sed -i.bak '/^  ingress:$/,/^    enabled: true$/ s/enabled: true/enabled: false/' "$WORK/repo/infra/k8s/platform/jitsi/values.yaml"
grep -A1 '^  ingress:$' "$WORK/repo/infra/k8s/platform/jitsi/values.yaml" | grep -q 'enabled: false' || fail "could not disable the Jitsi Ingress in the test copy"
rm -f "$WORK/repo/infra/k8s/platform/jitsi/values.yaml.bak"
# A plain Secret stands in for the sealed Jitsi secrets (#173).
k create namespace jitsi >/dev/null
k -n jitsi create secret generic jitsi-secrets --from-literal=JWT_APP_SECRET="$(openssl rand -hex 32)" \
  --from-literal=JICOFO_AUTH_PASSWORD="$(openssl rand -hex 16)" --from-literal=JVB_AUTH_USER=jvb \
  --from-literal=JVB_AUTH_PASSWORD="$(openssl rand -hex 16)" \
  --from-literal=JITSI_WEBHOOK_SECRET="$(openssl rand -hex 24)" >/dev/null
# Attendance events go to a receiver in the test instead of the api (#302).
sed -i.bak 's|http://api.prod.svc.cluster.local/|http://attendance-probe.jitsi.svc.cluster.local:8080/|' "$WORK/repo/infra/k8s/platform/jitsi/values.yaml"
grep -q 'attendance-probe' "$WORK/repo/infra/k8s/platform/jitsi/values.yaml" || fail "could not redirect the attendance events in the test copy"
rm -f "$WORK/repo/infra/k8s/platform/jitsi/values.yaml.bak"
# A plain Secret stands in for the sealed Grafana admin login.
k create namespace monitoring >/dev/null
k -n monitoring create secret generic grafana-admin --from-literal=admin-user=admin \
  --from-literal=admin-password="$(openssl rand -hex 16)" >/dev/null
cat <<YAML | k apply -f - >/dev/null
apiVersion: v1
kind: Pod
metadata: {name: gitd, namespace: argocd, labels: {app: gitd}}
spec:
  securityContext: {runAsNonRoot: true, runAsUser: 999, runAsGroup: 999, seccompProfile: {type: RuntimeDefault}}
  containers:
    - name: gitd
      image: $ARGOCD_IMAGE
      command: [sh, -c, "until [ -f /tmp/ready ]; do sleep 1; done; exec git daemon --reuseaddr --export-all --base-path=/tmp /tmp/r"]
      env: [{name: HOME, value: /tmp}]
      securityContext: {allowPrivilegeEscalation: false, capabilities: {drop: [ALL]}}
      ports: [{containerPort: 9418}]
---
apiVersion: v1
kind: Service
metadata: {name: gitd, namespace: argocd}
spec: {selector: {app: gitd}, ports: [{port: 9418}]}
YAML
k -n argocd wait pod/gitd --for=condition=Ready --timeout=120s >/dev/null
tar -C "$WORK/repo" -c . | k -n argocd exec -i gitd -- sh -c \
  'mkdir -p /tmp/r && tar -x -C /tmp/r && cd /tmp/r && git init -q -b main && git add -A &&
   git -c user.name=ci -c user.email=ci@example.invalid commit -qm ci && touch /tmp/ready'
pass "git server serves this checkout"

# ---------------------------------------------------------------------------
# 3. The one manual step after bootstrap.
# ---------------------------------------------------------------------------
# Argo CD creates the "default" project moments after it starts. An Application
# applied before that stays in InvalidSpecError, so wait for the project.
for _ in $(seq 1 60); do
  k -n argocd get appproject default >/dev/null 2>&1 && break
  sleep 2
done
k -n argocd get appproject default >/dev/null || fail "the default project was never created"
k apply -f - < "$WORK/repo/infra/argocd/root.yaml" >/dev/null

# ---------------------------------------------------------------------------
# 4. Convergence. Expected Applications come from the files themselves.
# ---------------------------------------------------------------------------
EXPECTED=$(grep -l "^kind: Application$" "$DIR"/apps/*.yaml | xargs -n1 basename | sed 's/\.yaml$//' | sort)
PLATFORM=$(grep -L 'sync-wave: "3"' $(grep -l "^kind: Application$" "$DIR"/apps/*.yaml) | xargs -n1 basename | sed 's/\.yaml$//' | sort)
status() { k -n argocd get applications -o jsonpath='{range .items[*]}{.metadata.name} {.status.sync.status} {.status.health.status}{"\n"}{end}'; }
done_ok=""
for _ in $(seq 1 180); do
  S=$(status 2>/dev/null || true)
  missing=$(comm -23 <(echo "$EXPECTED") <(echo "$S" | awk '{print $1}' | sort))
  notready=$(for a in $PLATFORM; do echo "$S" | grep -q "^$a Synced Healthy$" || echo "$a"; done)
  [[ -z $missing && -z $notready ]] && { done_ok=1; break; }
  sleep 10
done
if [[ -z $done_ok ]]; then
  echo "$S"; echo "missing: $missing"; echo "not ready: $notready"
  for a in $notready; do k -n argocd get application "$a" -o jsonpath='{.status.conditions}{"\n"}{.status.operationState.message}{"\n"}' 2>/dev/null; done
  # Pods that are not running, restarts (an OOM-killed repo-server shows
  # here) and node pressure, so a CI failure can be read from the log alone.
  k get pods -A --no-headers | grep -v -E ' Running | Completed ' || true
  k get pods -A -o jsonpath='{range .items[*]}{.metadata.namespace}/{.metadata.name} {range .status.containerStatuses[*]}{.restartCount}:{.lastState.terminated.reason} {end}{"\n"}{end}' | grep -E ' [1-9][0-9]*:' || true
  k describe node | grep -A8 -E '^Conditions:|^Allocated resources:' || true
  fail "the stack did not converge"
fi
pass "all $(echo "$EXPECTED" | wc -l | tr -d ' ') Applications created; $(echo "$PLATFORM" | wc -l | tr -d ' ') platform Applications Synced and Healthy"

# ---------------------------------------------------------------------------
# 5. Spot checks on what the Applications deployed.
# ---------------------------------------------------------------------------
k -n staging wait cluster/edurima-staging --for=condition=Ready --timeout=60s >/dev/null || fail "Postgres staging not Ready"
k -n staging rollout status deploy/edurima-staging-pooler-rw --timeout=120s >/dev/null || fail "PgBouncer staging not running"
for p in validatingpolicy/disallow-privileged-containers validatingpolicy/require-requests-and-memory-limits \
  imagevalidatingpolicy/verify-edurima-images; do
  k get "$p" >/dev/null || fail "policy $p missing"
done
pass "Postgres and PgBouncer up in staging, Kyverno policies active"

# ---------------------------------------------------------------------------
# 5b. Monitoring (#116): a stand-in api pod in staging serves metrics on the
# port named "metrics". Prometheus must find it through a ServiceMonitor and
# reach it through the allow-prometheus-scrape NetworkPolicy, as it will the
# real api. node-exporter's image (already on the node) listens on 9100.
# ---------------------------------------------------------------------------
NE_IMAGE=$(k -n monitoring get ds kps-prometheus-node-exporter -o jsonpath='{.spec.template.spec.containers[0].image}')
cat <<YAML | k apply -f - >/dev/null
apiVersion: v1
kind: Pod
metadata: {name: metrics-probe, namespace: staging, labels: {app.kubernetes.io/name: api, app.kubernetes.io/instance: metrics-probe}}
spec:
  securityContext: {runAsNonRoot: true, runAsUser: 65534, seccompProfile: {type: RuntimeDefault}}
  containers:
    - name: probe
      image: $NE_IMAGE
      args: ["--collector.disable-defaults", "--collector.cpu"]
      ports: [{name: metrics, containerPort: 9100}]
      resources: {requests: {cpu: 10m, memory: 16Mi}, limits: {memory: 32Mi}}
      securityContext: {allowPrivilegeEscalation: false, readOnlyRootFilesystem: true, capabilities: {drop: [ALL]}}
---
apiVersion: v1
kind: Service
metadata: {name: metrics-probe, namespace: staging, labels: {app.kubernetes.io/instance: metrics-probe}}
spec:
  selector: {app.kubernetes.io/instance: metrics-probe}
  ports: [{name: metrics, port: 9100, targetPort: metrics}]
---
apiVersion: monitoring.coreos.com/v1
kind: ServiceMonitor
metadata: {name: metrics-probe, namespace: staging}
spec:
  selector: {matchLabels: {app.kubernetes.io/instance: metrics-probe}}
  endpoints: [{port: metrics, interval: 10s}]
YAML
k -n staging wait pod/metrics-probe --for=condition=Ready --timeout=120s >/dev/null || fail "metrics probe pod not Ready"
# The Prometheus image is distroless (no shell, no wget): query it through
# the API server's service proxy instead.
PROM=/api/v1/namespaces/monitoring/services/kps-prometheus:http-web/proxy/api/v1
promql() { k get --raw "$PROM/query?query=$1" 2>/dev/null || true; }
scraped=""
for _ in $(seq 1 30); do
  promql 'up%7Bservice%3D%22metrics-probe%22%7D' | grep -q '"value":\[[0-9.]*,"1"\]' && { scraped=1; break; }
  sleep 10
done
[[ -n $scraped ]] || { promql 'up%7Bservice%3D%22metrics-probe%22%7D'; fail "Prometheus did not scrape the stand-in api metrics port"; }
k get --raw "$PROM/rules?type=alert" | grep -q EdurimaApiDown \
  || fail "the edurima-api alert rules are not loaded"
k -n monitoring rollout status deploy/kps-grafana --timeout=120s >/dev/null || fail "Grafana not running"
k -n monitoring get configmap dashboard-edurima-api >/dev/null || fail "API dashboard missing"
pass "Prometheus scrapes the api metrics port through the NetworkPolicy; alert rules and Grafana up"

# ---------------------------------------------------------------------------
# 5c. Trivy Operator (#146): Valkey in staging (a public image) gets a
# VulnerabilityReport, and Prometheus scrapes the operator's findings.
# ---------------------------------------------------------------------------
reported=""
for _ in $(seq 1 60); do
  k -n staging get vulnerabilityreports -o name 2>/dev/null | grep -q valkey && { reported=1; break; }
  sleep 10
done
# Always print one line per failed scan (private app images are expected
# here): when, which container and the final error.
k -n trivy-system logs deploy/trivy-operator --tail=-1 | python3 -c '
import json, sys
for line in sys.stdin:
    try:
        entry = json.loads(line)
    except ValueError:
        continue
    if entry.get("level") == "error":
        text = entry.get("status.message") or entry.get("error") or ""
        text = text[max(text.find("FATAL"), 0):].replace("\n", " ")
        print(entry.get("ts"), entry.get("container", ""), text[:900])' | head -40 || true
# On failure show why: finished scan jobs are deleted, so the operator and
# server logs and the events are the only trace of a failed scan.
if [[ -z $reported ]]; then
  k -n trivy-system get pods,jobs || true
  k get vulnerabilityreports -A 2>/dev/null | head -20 || true
  k -n trivy-system logs statefulset/trivy-server --tail=30 | cut -c1-600 || true
  k -n trivy-system get events --sort-by=.lastTimestamp | tail -30 || true
  fail "no VulnerabilityReport for Valkey in staging"
fi
scraped=""
for _ in $(seq 1 30); do
  promql 'up%7Bservice%3D%22trivy-operator%22%7D' | grep -q '"value":\[[0-9.]*,"1"\]' && { scraped=1; break; }
  sleep 10
done
[[ -n $scraped ]] || fail "Prometheus does not scrape the Trivy Operator"
k get --raw "$PROM/rules?type=alert" | grep -q CriticalVulnerabilityInRunningImage || fail "the Trivy alert rule is not loaded"
pass "Trivy Operator reports Valkey's vulnerabilities; findings scraped and alert rule loaded"

# ---------------------------------------------------------------------------
# 5c2. Platform metrics (#300): Prometheus scrapes cert-manager, the Argo CD
# controller, Postgres and Valkey (each through its namespace's
# NetworkPolicy), the platform alert rules are loaded and the upstream
# dashboards are in place.
# ---------------------------------------------------------------------------
for job in cert-manager argocd postgres valkey jvb; do
  scraped=""
  for _ in $(seq 1 30); do
    promql "up%7Bjob%3D%22$job%22%7D" | grep -q '"value":\[[0-9.]*,"1"\]' && { scraped=1; break; }
    sleep 10
  done
  [[ -n $scraped ]] || { promql "up%7Bjob%3D%22$job%22%7D"; fail "Prometheus does not scrape job $job"; }
done
promql 'argocd_app_info%7Bname%3D%22root%22%7D' | grep -q '"health_status"' || fail "argocd_app_info has no series for the root Application"
promql 'redis_memory_max_bytes%7Bnamespace%3D%22staging%22%7D' | grep -q '"value":\[[0-9.]*,"201326592"\]' \
  || fail "the Valkey exporter does not report maxmemory 192mb"
rules=$(k get --raw "$PROM/rules?type=alert")
for rule in CertificateNotReady CertificateExpiringSoon PostgresInstanceDown PostgresReplicationLag \
  PostgresWALArchiveFailing ArgoAppDegraded ArgoAppOutOfSync ValkeyDown ValkeyMemoryHigh \
  VideobridgeDown VideobridgeOverloaded VideobridgePacketLoss LoginFailureSpike StaffLoginNewCountry \
  WorkerDown JobQueueStuck JobsGivenUp LectureRemindersStopped; do
  [[ $rules == *"\"$rule\""* ]] || fail "alert rule $rule is not loaded"
done
k -n monitoring get configmap dashboard-cnpg dashboard-argocd dashboard-edurima-operations >/dev/null || fail "platform dashboards missing"
promql jitsi_jvb_stress | grep -q '"namespace":"jitsi"' || fail "the videobridge does not report its stress level"
pass "cert-manager, Argo CD, Postgres, Valkey and the videobridge scraped; platform alert rules and dashboards loaded"

# ---------------------------------------------------------------------------
# 5d. Logging (#117): a pod in staging prints one JSON line shaped like the
# api's logs. Alloy must ship it to Loki, and Loki must find it by request_id
# (structured metadata, no JSON parsing in the query), which is how an
# operator traces one request in Grafana.
# ---------------------------------------------------------------------------
VK_IMAGE=$(k -n staging get deploy valkey -o jsonpath='{.spec.template.spec.containers[0].image}')
RID="0193f0c4-test-4000-8000-$(date +%s)"
cat <<YAML | k apply -f - >/dev/null
apiVersion: v1
kind: Pod
metadata: {name: log-probe, namespace: staging, labels: {app.kubernetes.io/name: log-probe}}
spec:
  securityContext: {runAsNonRoot: true, runAsUser: 999, seccompProfile: {type: RuntimeDefault}}
  containers:
    - name: probe
      image: $VK_IMAGE
      command: ["sh", "-c", "echo '{\"event\":\"request finished\",\"level\":\"info\",\"request_id\":\"$RID\",\"tenant_id\":\"t-probe\"}'; sleep 3600"]
      resources: {requests: {cpu: 5m, memory: 8Mi}, limits: {memory: 16Mi}}
      securityContext: {allowPrivilegeEscalation: false, readOnlyRootFilesystem: true, capabilities: {drop: [ALL]}}
YAML
k -n staging wait pod/log-probe --for=condition=Ready --timeout=120s >/dev/null || fail "log probe pod not Ready"
k -n monitoring rollout status statefulset/loki --timeout=180s >/dev/null || fail "Loki not running"
k -n monitoring rollout status daemonset/alloy --timeout=120s >/dev/null || fail "Alloy not running"
LOKI=/api/v1/namespaces/monitoring/services/loki:http-metrics/proxy/loki/api/v1
LOGQL=$(python3 -c 'import sys,urllib.parse;print(urllib.parse.quote(sys.argv[1]))' \
  "{namespace=\"staging\",pod=\"log-probe\",level=\"info\"} | request_id=\"$RID\"")
found=""
for _ in $(seq 1 30); do
  k get --raw "$LOKI/query_range?query=$LOGQL&limit=5" 2>/dev/null | grep -q "request finished" && { found=1; break; }
  sleep 10
done
[[ -n $found ]] || { k -n monitoring logs ds/alloy -c alloy --tail=30; fail "Loki has no log line for request_id $RID"; }
k -n monitoring get configmap datasource-loki >/dev/null || fail "Grafana Loki data source missing"
pass "Alloy ships pod logs to Loki; one request is found by request_id"

# ---------------------------------------------------------------------------
# 5e. Uptime (#119): the blackbox exporter probes a URL (here Grafana's health
# endpoint, as the public URLs are not reachable from a test cluster), the
# uptime alert rules are loaded, and Alertmanager runs our routes (Telegram
# for alerts, the heartbeat for Watchdog) without the notify Secret.
# ---------------------------------------------------------------------------
cat <<YAML | k apply -f - >/dev/null
apiVersion: monitoring.coreos.com/v1
kind: Probe
metadata: {name: uptime-test, namespace: monitoring}
spec:
  prober: {url: blackbox-exporter.monitoring.svc:9115, path: /probe}
  module: http_2xx
  interval: 10s
  targets: {staticConfig: {static: ["http://kps-grafana.monitoring.svc/api/health"]}}
YAML
probed=""
for _ in $(seq 1 30); do
  promql 'probe_success%7Bjob%3D%22probe%2Fmonitoring%2Fuptime-test%22%7D' | grep -q '"value":\[[0-9.]*,"1"\]' && { probed=1; break; }
  sleep 10
done
[[ -n $probed ]] || { k -n monitoring get pods -l app.kubernetes.io/name=prometheus-blackbox-exporter; fail "the blackbox exporter did not probe Grafana"; }
k get --raw "$PROM/rules?type=alert" | grep -q EndpointDown || fail "the uptime alert rules are not loaded"
AM=/api/v1/namespaces/monitoring/services/kps-alertmanager:http-web/proxy/api/v2/status
amcfg=$(k get --raw "$AM" 2>/dev/null || true)
[[ $amcfg == *telegram-chat-id* && $amcfg == *heartbeat-url* ]] || { echo "$amcfg" | head -c 600; fail "Alertmanager is not running the Telegram and heartbeat routes"; }
pass "blackbox probes succeed; uptime alerts loaded; Alertmanager routes to Telegram and the heartbeat"

# ---------------------------------------------------------------------------
# 5f. Jitsi (#173): the videobridge is Healthy only once it has joined
# Prosody with the sealed password, so the Application being Healthy already
# proves web, Prosody, Jicofo and JVB talk. Here: Prosody accepts only tokens
# signed for Edurima, with no guest (anonymous) domain, and room owners come
# from the token.
# ---------------------------------------------------------------------------
pcfg=$(k -n jitsi exec statefulset/jitsi-prosody -- cat /run/prosody/config/conf.d/jitsi-meet.cfg.lua 2>/dev/null || true)
# The config holds the JWT secret, so it is never printed.
# On failure show the pods and the exec error (stderr only: stdout is secret).
if [[ -z $pcfg ]]; then
  k -n jitsi get pods -o wide || true
  k -n jitsi exec statefulset/jitsi-prosody -- ls -la /run/prosody/config/conf.d 2>&1 >/dev/null | tail -5 || true
  k -n jitsi exec statefulset/jitsi-prosody -- ls /run/prosody/config/conf.d 2>/dev/null || true
  fail "cannot read the Prosody config from statefulset/jitsi-prosody"
fi
[[ $pcfg == *'authentication = "token"'* ]] || fail "Prosody does not require a JWT"
[[ $pcfg == *'app_id = "edurima"'* && $pcfg == *app_secret* ]] || fail "Prosody does not check tokens against the Edurima app id and secret"
[[ $pcfg == *'allow_empty_token = false'* ]] || fail "Prosody lets a connection in without a token"
[[ $pcfg != *'guest.meet.edurima.com'* ]] || fail "Prosody has a guest domain: rooms would open without a token"
[[ $pcfg == *token_affiliation* ]] || fail "room owners do not come from the token"
k -n jitsi get service jitsi-jvb -o jsonpath='{.spec.ports[0].protocol}/{.spec.ports[0].port}' | grep -qx 'UDP/10000' || fail "JVB media port is not UDP 10000"
pass "Jitsi runs token-only (no guests), owners from the token, media on UDP 10000"

# Token trust (#301), asked of the running Prosody over BOSH (XMPP on HTTP):
# a production token logs in; a token with the staging issuer or signed with
# another key is refused. The tokens are for this throwaway cluster only.
cat <<YAML | k apply -f - >/dev/null
apiVersion: v1
kind: Pod
metadata: {name: token-probe, namespace: jitsi}
spec:
  automountServiceAccountToken: false
  securityContext: {runAsNonRoot: true, runAsUser: 999, runAsGroup: 999, seccompProfile: {type: RuntimeDefault}}
  containers:
    - name: probe
      image: $VK_IMAGE
      command: ["sleep", "3600"]
      securityContext: {allowPrivilegeEscalation: false, readOnlyRootFilesystem: true, capabilities: {drop: ["ALL"]}}
      resources: {requests: {cpu: 5m, memory: 8Mi}, limits: {memory: 32Mi}}
YAML
k -n jitsi wait --for=condition=Ready pod/token-probe --timeout=120s >/dev/null || fail "token probe pod not Ready"
PROD_KEY=$(k -n jitsi get secret jitsi-secrets -o jsonpath='{.data.JWT_APP_SECRET}' | base64 -d)
# mint ISSUER KEY: a lecture token as the API signs it (cohorts/live.py).
mint() {
  KEY="$2" python3 - "$1" <<'PYTHON'
import base64, hashlib, hmac, json, os, sys, time

def b64(data):
    """URL-safe base64 without padding, as JWT needs."""
    return base64.urlsafe_b64encode(data).rstrip(b"=")

claims = {"aud": "jitsi", "iss": sys.argv[1], "sub": "meet.edurima.com", "room": "trust-test",
          "nbf": int(time.time()) - 10, "exp": int(time.time()) + 300,
          "context": {"user": {"id": "1", "name": "Probe", "moderator": False}}}
head = b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode()) + b"." + b64(json.dumps(claims).encode())
print((head + b"." + b64(hmac.new(os.environ["KEY"].encode(), head, hashlib.sha256).digest())).decode())
PYTHON
}
# login TOKEN: Prosody's answer to an XMPP login with that token.
login() {
  local url="http://jitsi-prosody.jitsi.svc:5280/http-bind?room=trust-test&token=$1" ns="xmlns='http://jabber.org/protocol/httpbind'" out sid
  post() { k -n jitsi exec token-probe -- wget -T 10 -q -O - --header "Host: meet.edurima.com" --header "Content-Type: text/xml" --post-data "$1" "$url" 2>&1 || true; }
  out=$(post "<body $ns rid='1001' to='meet.edurima.com' ver='1.6' wait='5' hold='1' xml:lang='en' xmlns:xmpp='urn:xmpp:xbosh' xmpp:version='1.0'/>")
  sid=$(sed -n "s/.*[ ]sid=['\"]\([^'\"]*\)['\"].*/\1/p" <<<"$out" | head -1)
  [[ -n $sid ]] || { echo "no session: $out"; return; }
  post "<body $ns rid='1002' sid='$sid'><auth xmlns='urn:ietf:params:xml:ns:xmpp-sasl' mechanism='ANONYMOUS'/></body>"
}
answer=$(login "$(mint edurima "$PROD_KEY")")
[[ $answer == *"<success"* ]] || { echo "${answer:0:600}"; fail "Prosody refused a valid production token"; }
STAGING_KEY=$(openssl rand -hex 32)
for case in "edurima-staging $STAGING_KEY" "edurima-staging $PROD_KEY" "edurima $STAGING_KEY"; do
  # shellcheck disable=SC2086
  answer=$(login "$(mint $case)")
  [[ $answer == *"<failure"* && $answer != *"<success"* ]] || { echo "${answer:0:600}"; fail "Prosody did not refuse a token with issuer ${case% *}"; }
done
k -n jitsi delete pod token-probe --wait=false >/dev/null
pass "Prosody accepts production tokens and refuses the staging issuer and foreign keys"

# Attendance (#302): a client joins and leaves a room through Prosody and
# Jicofo, and the events must arrive with the user id and the webhook secret.
# The room name has capitals, as older lectures do; XMPP lower-cases it.
k -n jitsi create configmap attendance-probe --from-literal=probe.py="$(cat "$DIR/tests/jitsi_probe.py")" >/dev/null
cat <<YAML | k apply -f - >/dev/null
apiVersion: v1
kind: Service
metadata: {name: attendance-probe, namespace: jitsi}
spec: {selector: {app: attendance-probe}, ports: [{port: 8080}]}
---
apiVersion: v1
kind: Pod
metadata: {name: attendance-probe, namespace: jitsi, labels: {app: attendance-probe}}
spec:
  automountServiceAccountToken: false
  securityContext: {runAsNonRoot: true, runAsUser: 65534, runAsGroup: 65534, seccompProfile: {type: RuntimeDefault}}
  containers:
    - name: probe
      image: python:3.13-alpine@sha256:2dafa4c95926379dcc636436837cce19e084c7c42cf65f141e011529febca06e
      # The pause lets the NetworkPolicies learn this new pod first (#307).
      command: ["sh", "-c", "sleep 15; python /probe/probe.py; sleep 3600"]
      env:
        - {name: BOSH_URL, value: "http://jitsi-prosody:5280/http-bind"}
        - {name: DOMAIN, value: meet.edurima.com}
        - {name: ROOM, value: edurima-AbC123xY}
        - {name: KEY, valueFrom: {secretKeyRef: {name: jitsi-secrets, key: JWT_APP_SECRET}}}
        - {name: WEBHOOK_SECRET, valueFrom: {secretKeyRef: {name: jitsi-secrets, key: JITSI_WEBHOOK_SECRET}}}
      securityContext: {allowPrivilegeEscalation: false, readOnlyRootFilesystem: true, capabilities: {drop: ["ALL"]}}
      resources: {requests: {cpu: 5m, memory: 24Mi}, limits: {memory: 64Mi}}
      volumeMounts: [{name: probe, mountPath: /probe}]
  volumes: [{name: probe, configMap: {name: attendance-probe}}]
YAML
k -n jitsi wait --for=condition=Ready pod/attendance-probe --timeout=180s >/dev/null || fail "attendance probe pod not Ready"
events=""
for _ in $(seq 1 24); do
  events=$(k -n jitsi logs attendance-probe 2>/dev/null || true)
  [[ $events == *"occupant/left"* || $events == *"no '"* || $events == *Traceback* ]] && break
  sleep 5
done
for kind in joined left; do
  line=$(grep "/integrations/jitsi/events/occupant/$kind" <<<"$events" || true)
  [[ $line == *'"authenticated": true'* && $line == *'"room_name": "edurima-abc123xy"'* && $line == *0193f0c4-0000-7000-8000-000000000302* ]] \
    || { tail -c 1500 <<<"$events"; k -n jitsi logs statefulset/jitsi-prosody --tail=20 | cut -c1-300; fail "no valid '$kind' attendance event"; }
done
k -n jitsi delete pod/attendance-probe service/attendance-probe configmap/attendance-probe --wait=false >/dev/null
pass "joining and leaving a lecture sends signed attendance events with the user id"

# ---------------------------------------------------------------------------
# 5g. Platform NetworkPolicies (#299): monitoring, jitsi and trivy-system
# accept connections only from their own pods (plus Traefik and Prometheus
# where listed). A probe pod in a namespace with no policies must not reach
# Grafana, Loki, Prosody or the Trivy operator; the same probe inside
# monitoring must reach Grafana (control: the probe itself works).
# The probe reuses the Valkey image, already on the node (busybox wget).
# ---------------------------------------------------------------------------
PROBE_IMAGE=$(sed -n 's/^ *image: \(valkey\/valkey:.*\)/\1/p' "$ROOT/infra/k8s/platform/valkey/valkey.yaml" | head -1)
k create namespace netpol-probe >/dev/null
# One long-running probe pod per namespace; wget runs through kubectl exec.
for ns in netpol-probe monitoring; do
  cat <<YAML | k apply -f - >/dev/null
apiVersion: v1
kind: Pod
metadata: {name: netpol-probe, namespace: $ns, labels: {app.kubernetes.io/name: netpol-probe}}
spec:
  automountServiceAccountToken: false
  securityContext: {runAsNonRoot: true, runAsUser: 999, runAsGroup: 999, seccompProfile: {type: RuntimeDefault}}
  containers:
    - name: probe
      image: $PROBE_IMAGE
      command: ["sleep", "3600"]
      securityContext: {allowPrivilegeEscalation: false, readOnlyRootFilesystem: true, capabilities: {drop: ["ALL"]}}
      resources: {requests: {cpu: 10m, memory: 16Mi}, limits: {memory: 32Mi}}
YAML
  k -n "$ns" wait --for=condition=Ready pod/netpol-probe --timeout=120s >/dev/null || fail "probe pod not ready in $ns"
done
# reach NS URL: 0 when a TCP connection opens (any HTTP answer, even an
# error status), 1 when it is dropped or refused.
reach() {
  local out
  out=$(k -n "$1" exec netpol-probe -- wget -T 5 -q -O /dev/null "$2" 2>&1) && return 0
  [[ $out == *"server returned error"* || $out == *"HTTP/"* ]] && return 0
  return 1
}
reach monitoring http://kps-grafana.monitoring.svc/api/health || fail "probe inside monitoring cannot reach Grafana (control)"
TRIVY_SVC=$(k -n trivy-system get svc -l app.kubernetes.io/name=trivy-operator -o jsonpath='{.items[0].metadata.name}.trivy-system.svc:{.items[0].spec.ports[0].port}')
for url in http://kps-grafana.monitoring.svc/api/health http://loki.monitoring.svc:3100/ready \
  http://kps-alertmanager.monitoring.svc:9093/-/healthy http://jitsi-prosody.jitsi.svc:5280/ \
  "http://$TRIVY_SVC/metrics"; do
  ! reach netpol-probe "$url" || fail "a pod outside the platform namespaces reached $url"
done
k delete namespace netpol-probe --wait=false >/dev/null
k -n monitoring delete pod netpol-probe --wait=false >/dev/null
pass "platform namespaces refuse pods from other namespaces; same-namespace traffic flows"

# ---------------------------------------------------------------------------
# 5g2. ClamAV (#152): a pod labelled as the staging worker sends the EICAR
# test file (harmless, every scanner must flag it) and a clean text over
# clamd's INSTREAM protocol. The same pod without the worker label is refused.
# ---------------------------------------------------------------------------
for who in worker other; do
  cat <<YAML | k apply -f - >/dev/null
apiVersion: v1
kind: Pod
metadata: {name: clamav-probe-$who, namespace: staging, labels: {app.kubernetes.io/name: $who}}
spec:
  automountServiceAccountToken: false
  securityContext: {runAsNonRoot: true, runAsUser: 999, runAsGroup: 999, seccompProfile: {type: RuntimeDefault}}
  containers:
    - name: probe
      image: $PROBE_IMAGE
      command: ["sleep", "3600"]
      securityContext: {allowPrivilegeEscalation: false, readOnlyRootFilesystem: true, capabilities: {drop: ["ALL"]}}
      resources: {requests: {cpu: 5m, memory: 8Mi}, limits: {memory: 32Mi}}
YAML
  k -n staging wait --for=condition=Ready "pod/clamav-probe-$who" --timeout=120s >/dev/null || fail "ClamAV probe pod not ready"
done
# scan POD TEXT: clamd's answer. A chunk is a 4-byte length, then the bytes;
# a zero length ends the file. The sleep keeps the connection open for the reply.
scan() {
  local size
  size=$(printf '\\%03o' "${#2}")
  k -n staging exec "$1" -- sh -c \
    '{ printf "zINSTREAM\0\0\0\0$1"; printf %s "$2"; printf "\0\0\0\0"; sleep 3; } | timeout 10 nc clamav.clamav.svc.cluster.local 3310' \
    sh "$size" "$2" 2>/dev/null | tr -d '\0' || true
}
# Written in two parts, so this file itself is not flagged by scanners.
EICAR='X5O!P%@AP[4\PZX54(P^)7CC)7}$EICAR-STANDARD-''ANTIVIRUS-TEST-FILE!$H+H*'
answer=""
for _ in 1 2 3 4 5 6; do answer=$(scan clamav-probe-worker "$EICAR"); [[ -n $answer ]] && break; sleep 5; done
[[ $answer == *FOUND* ]] || { k -n clamav get pods; k -n clamav logs deploy/clamav -c clamd --tail=20; fail "ClamAV did not flag the EICAR file: '$answer'"; }
answer=$(scan clamav-probe-worker "a normal file")
[[ $answer == "stream: OK" ]] || fail "ClamAV did not pass a clean file: '$answer'"
answer=$(scan clamav-probe-other "a normal file")
[[ -z $answer ]] || fail "a pod that is not a worker reached ClamAV: '$answer'"
k -n staging delete pod clamav-probe-worker clamav-probe-other --wait=false >/dev/null
pass "ClamAV flags the EICAR file, passes a clean one, and answers workers only"

# ---------------------------------------------------------------------------
# 5h. Priorities and CPU budget (#298): every pod has a priority class, the
# tiers are as designed, and all CPU requests together fit the production
# node (2 OCPU). Requests above that would leave pods Pending.
# The app pods cannot run here (private images), so their requests are added
# from the values files: prod api and web 2 x 100m each, worker 50m; staging
# 3 x 25m, and a transcoder run in each (10m). metrics-server (100m) is off in this k3s. Test probes and Trivy scan
# jobs (they wait for free CPU) are left out.
# ---------------------------------------------------------------------------
k get pods -A -o json > "$WORK/pods.json"
python3 - "$WORK/pods.json" <<'PYTHON' || fail "priority classes or CPU budget"
import json, sys
from collections import defaultdict

NODE_CPU = 2000
APP_CPU = {"edurima-critical": 400, "edurima-platform": 50, "edurima-best-effort": 95}
APP_MEM = {"edurima-critical": 1024, "edurima-platform": 256, "edurima-best-effort": 1280}
UNITS = {"Ki": 1 / 1024, "Mi": 1, "Gi": 1024}
# (namespace, pod name prefix): expected class.
EXPECTED = {
    ("prod", "edurima-prod-1"): "edurima-critical",
    ("prod", "edurima-prod-pooler"): "edurima-critical",
    ("staging", "edurima-staging-1"): "edurima-best-effort",
    ("jitsi", "jitsi-jvb"): "edurima-platform",
    ("monitoring", "prometheus-kps"): "edurima-platform",
    ("monitoring", "kps-grafana"): "edurima-best-effort",
    ("monitoring", "loki"): "edurima-best-effort",
    ("monitoring", "alloy"): "edurima-best-effort",
    ("trivy-system", "trivy-server"): "edurima-best-effort",
}


def cpu(value):
    """CPU quantity in millicores."""
    return int(value[:-1]) if value.endswith("m") else int(float(value) * 1000)


def mem(value):
    """Memory quantity in MiB."""
    return float(value[:-2]) * UNITS[value[-2:]] if value[-2:] in UNITS else float(value) / 2**20


used, memory, bad, seen = defaultdict(int), defaultdict(float), [], set()
for pod in json.load(open(sys.argv[1]))["items"]:
    ns, name = pod["metadata"]["namespace"], pod["metadata"]["name"]
    app = pod["metadata"].get("labels", {}).get("app.kubernetes.io/name", "")
    cls = pod["spec"].get("priorityClassName")
    if not cls:
        bad.append(f"{ns}/{name} has no priority class")
    for (want_ns, prefix), want in EXPECTED.items():
        if ns == want_ns and name.startswith(prefix):
            seen.add((want_ns, prefix))
            if cls != want:
                bad.append(f"{ns}/{name} is {cls}, expected {want}")
    if pod["status"]["phase"] in ("Succeeded", "Failed") or "probe" in name.split("-")[1:]:
        continue
    if name.startswith("scan-") or (ns in ("staging", "prod") and app in ("api", "web", "worker", "transcoder", "api-migrate")):
        continue
    for container in pod["spec"]["containers"]:
        requests = container.get("resources", {}).get("requests", {})
        used[cls] += cpu(requests.get("cpu", "0"))
        memory[cls] += mem(requests.get("memory", "0Mi"))
bad += [f"no pod matches {ns}/{prefix}*" for ns, prefix in EXPECTED.keys() - seen]
for cls, extra in APP_CPU.items():
    used[cls] += extra
    memory[cls] += APP_MEM[cls]
used["system-node-critical"] += 100
for cls in sorted(used):
    print(f"  {cls}: {used[cls]}m CPU, {memory[cls]:.0f}Mi memory requested")
total = sum(used.values())
print(f"  total: {total}m of {NODE_CPU}m CPU, {sum(memory.values()):.0f}Mi memory")
if total > NODE_CPU:
    bad.append(f"CPU requests {total}m do not fit the {NODE_CPU}m node")
print("\n".join(bad))
sys.exit(bool(bad))
PYTHON
pass "every pod has a priority class; CPU requests fit the 2 OCPU node"

# ---------------------------------------------------------------------------
# 6. Least privilege: the edurima project may not deploy to kube-system.
# ---------------------------------------------------------------------------
cat <<YAML | k apply -f - >/dev/null
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata: {name: escape-test, namespace: argocd}
spec:
  project: edurima
  source: {repoURL: "$LOCAL_URL", targetRevision: main, path: infra/k8s/platform/valkey}
  destination: {server: "https://kubernetes.default.svc", namespace: kube-system}
YAML
cond=""
for _ in $(seq 1 30); do
  cond=$(k -n argocd get application escape-test -o jsonpath='{.status.conditions[*].type}' 2>/dev/null || true)
  [[ $cond == *InvalidSpecError* ]] && break; sleep 2
done
[[ $cond == *InvalidSpecError* ]] || fail "edurima project allowed kube-system (conditions: $cond)"
k -n kube-system get deploy valkey >/dev/null 2>&1 && fail "valkey was deployed to kube-system"
pass "edurima project refuses namespaces outside staging and prod"
