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
#      Kyverno and its policies, Postgres and Valkey in both environments.
#   5. Postgres staging is Ready, PgBouncer is up, the policies are active.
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
