#!/usr/bin/env bash
# cluster-test.sh: prove the namespace rules (#55, #144) on a real k3s.
#
# Starts k3s in a throwaway container (same distribution as production, with
# its built-in NetworkPolicy controller), applies the manifests in this folder
# and checks the acceptance criteria:
#   1. A privileged pod is rejected by Pod Security admission.
#   2. A pod without requests/limits is rejected by the ResourceQuota.
#   3. A pod in prod reaches an api pod in prod (the allow rules work).
#   4. A pod in staging cannot reach that api pod (isolation works).
# Usage (needs Docker):  infra/k8s/platform/namespaces/tests/cluster-test.sh
set -euo pipefail

# Pinned images: k3s v1.33.13+k3s2 and busybox 1.37.0 (multi-arch).
K3S_IMAGE="${K3S_IMAGE:-rancher/k3s:v1.33.13-k3s2@sha256:ada5ff2e138120efe877f76d514dedda65b304122112b982eab532732c028c89}"
BUSYBOX="busybox:1.37.0@sha256:5b0da975d434fb4475a57a353c505122dffbe8b066b7414a3a4391e20bc41028"
DIR="$(cd "$(dirname "$0")/.." && pwd)"
NAME="edurima-ns-test-$$"

# Run kubectl inside the k3s container.
k() { docker exec -i "$NAME" kubectl "$@"; }
pass() { echo "PASS  $*"; }
fail() { echo "FAIL  $*"; exit 1; }

# Always remove the container, even when a check fails.
trap 'docker rm -f "$NAME" >/dev/null 2>&1 || true' EXIT

# ---------------------------------------------------------------------------
# Start k3s and wait until the node and CoreDNS are ready. Traefik and
# metrics-server are not needed for these checks.
# ---------------------------------------------------------------------------
docker run -d --name "$NAME" --privileged --tmpfs /run --tmpfs /var/run \
  "$K3S_IMAGE" server --disable=traefik --disable=metrics-server >/dev/null
# The API answers before the node registers and before CoreDNS is deployed,
# so wait for each object to exist before waiting on its condition.
for _ in $(seq 1 90); do
  k get node -o name 2>/dev/null | grep -q node && k -n kube-system get deploy coredns >/dev/null 2>&1 && break
  sleep 2
done
k wait --for=condition=Ready node --all --timeout=120s >/dev/null
k -n kube-system wait --for=condition=Available deploy/coredns --timeout=120s >/dev/null

# ---------------------------------------------------------------------------
# Apply the manifests exactly as production will.
# ---------------------------------------------------------------------------
k apply -f - < "$DIR/namespaces.yaml" >/dev/null
k apply -f - < "$DIR/quota-staging.yaml" >/dev/null
k apply -f - < "$DIR/quota-prod.yaml" >/dev/null
for env in staging prod; do k apply -n "$env" -f - < "$DIR/network-policies.yaml" >/dev/null; done

# A pod spec that meets Pod Security "restricted": $1 name, $2 namespace,
# $3 app label, $4 extra container fields, $5 command.
pod() {
cat <<YAML
apiVersion: v1
kind: Pod
metadata: {name: $1, namespace: $2, labels: {app.kubernetes.io/name: $3}}
spec:
  automountServiceAccountToken: false
  securityContext: {runAsNonRoot: true, runAsUser: 65534, runAsGroup: 65534, seccompProfile: {type: RuntimeDefault}}
  containers:
    - name: main
      image: $BUSYBOX
      command: ["sh", "-c", "$5"]
      securityContext: {allowPrivilegeEscalation: false, capabilities: {drop: ["ALL"]}}
$4
YAML
}
RES='      resources: {requests: {cpu: 10m, memory: 16Mi}, limits: {memory: 32Mi}}'

# ---------------------------------------------------------------------------
# 1. Privileged pod: must fail Pod Security admission.
# ---------------------------------------------------------------------------
PRIV=$(pod priv staging tool "$RES" "sleep 1" | sed 's/allowPrivilegeEscalation: false/privileged: true/')
if OUT=$(k apply -f - <<<"$PRIV" 2>&1); then fail "privileged pod was admitted"; fi
grep -q 'violates PodSecurity "restricted' <<<"$OUT" && pass "privileged pod rejected" || fail "unexpected error: $OUT"

# ---------------------------------------------------------------------------
# 2. Pod without requests or limits: must fail the ResourceQuota.
# ---------------------------------------------------------------------------
if OUT=$(k apply -f - <<<"$(pod nolimits prod tool "" "sleep 1")" 2>&1); then fail "pod without limits was admitted"; fi
grep -q 'must specify' <<<"$OUT" && pass "pod without limits rejected" || fail "unexpected error: $OUT"

# ---------------------------------------------------------------------------
# 3 and 4. Network isolation. An "api" web server in prod, a "web" client in
# prod (allowed by allow-web-to-api) and a "web" client in staging (no rule
# allows another namespace).
# ---------------------------------------------------------------------------
SERVE="mkdir -p /tmp/w && echo ok > /tmp/w/index.html && httpd -f -p 8080 -h /tmp/w"
k apply -f - <<<"$(pod api prod api "$RES
      ports: [{name: http, containerPort: 8080}]" "$SERVE")" >/dev/null
k -n prod expose pod api --name api --port 80 --target-port http >/dev/null
k apply -f - <<<"$(pod client prod web "$RES" "sleep 3600")" >/dev/null
k apply -f - <<<"$(pod client staging web "$RES" "sleep 3600")" >/dev/null
for ns in prod staging; do k -n "$ns" wait --for=condition=Ready pod --all --timeout=120s >/dev/null; done

# Allowed path: retry while the policy controller syncs.
ok=0
for _ in $(seq 1 15); do
  if k -n prod exec client -- wget -q -T 3 -O- http://api.prod.svc.cluster.local >/dev/null 2>&1; then ok=1; break; fi
  sleep 2
done
[[ $ok == 1 ]] && pass "prod web reaches prod api" || fail "prod web cannot reach prod api"

# Denied path: every attempt must fail.
for _ in 1 2 3; do
  if k -n staging exec client -- wget -q -T 3 -O- http://api.prod.svc.cluster.local >/dev/null 2>&1; then
    fail "staging reached prod"
  fi
done
pass "staging cannot reach prod"
echo "All namespace checks passed."
