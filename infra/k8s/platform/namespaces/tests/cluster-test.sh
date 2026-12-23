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
#   5. When memory runs short, a critical pod pushes out the best-effort pod
#      and leaves the default-priority one running (#298).
# Usage (needs Docker):  infra/k8s/platform/namespaces/tests/cluster-test.sh
set -euo pipefail

# busybox 1.37.0 (multi-arch), pinned. k3s comes from the shared helper.
BUSYBOX="busybox:1.37.0@sha256:5b0da975d434fb4475a57a353c505122dffbe8b066b7414a3a4391e20bc41028"
DIR="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=../../../tests/lib-k3s.sh
source "$DIR/../../tests/lib-k3s.sh"
start_k3s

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

# ---------------------------------------------------------------------------
# 5. Priority classes (#298). Memory requests fill the node: a best-effort pod
# takes 50% and a pod with no class 15%, so a critical pod asking for 50% only
# fits if the scheduler removes one of them. This proves the scheduler's
# choice; the kubelet's eviction under real memory pressure reads the same
# priority but would make the CI runner itself unstable.
# ---------------------------------------------------------------------------
k create namespace squeeze >/dev/null
ALLOC=$(k get nodes -o jsonpath='{.items[0].status.allocatable.memory}')
# Kubernetes prints whole mebibytes as Mi and everything else as Ki.
case $ALLOC in
  *Ki) ALLOC=${ALLOC%Ki} ;;
  *Mi) ALLOC=$((${ALLOC%Mi} * 1024)) ;;
  *) fail "unexpected memory unit: $ALLOC" ;;
esac
# $1 name, $2 share of the node's memory in percent, $3 class line or empty.
squeeze_pod() {
cat <<YAML | k apply -f - >/dev/null
apiVersion: v1
kind: Pod
metadata: {name: $1, namespace: squeeze}
spec:
  $3
  terminationGracePeriodSeconds: 1
  containers:
    - name: main
      image: $BUSYBOX
      command: ["sleep", "3600"]
      resources: {requests: {cpu: 10m, memory: $((ALLOC * $2 / 100))Ki}}
YAML
}
squeeze_pod low 50 "priorityClassName: edurima-best-effort"
squeeze_pod default 15 ""
k -n squeeze wait --for=condition=Ready pod/low pod/default --timeout=120s >/dev/null || fail "squeeze pods not Ready"
[[ $(k -n squeeze get pod default -o jsonpath='{.spec.priorityClassName}') == edurima-platform ]] \
  || fail "a pod without a class did not get edurima-platform"
squeeze_pod high 50 "priorityClassName: edurima-critical"
k -n squeeze wait --for=condition=Ready pod/high --timeout=120s >/dev/null || { k -n squeeze describe pod high | tail -15; fail "the critical pod was not scheduled"; }
! k -n squeeze get pod low >/dev/null 2>&1 || fail "the best-effort pod was not removed"
[[ $(k -n squeeze get pod default -o jsonpath='{.status.phase}') == Running ]] || fail "the default-priority pod was removed"
pass "a critical pod pushes out the best-effort pod; the default-priority pod keeps running"
echo "All namespace checks passed."
