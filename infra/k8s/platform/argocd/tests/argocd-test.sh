#!/usr/bin/env bash
# argocd-test.sh: prove the Argo CD setup (#56) on a real k3s.
#   1. Argo CD installs from our values in a "restricted" namespace, with
#      argocd-secret supplied from outside the chart (as the sealed one is).
#   2. The admin login works with the bcrypt hash in that Secret, and a wrong
#      password is refused.
#   3. The Ingress is for argocd.edurima.com with a cert-manager certificate.
#   4. Self-management: an Application for the same chart and values, named
#      like the release, syncs and its workloads stay Healthy (Argo CD
#      adopts itself).
#   5. infra/argocd/apps/argocd.yaml is accepted by the API server.
# Usage (needs Docker and internet):  infra/k8s/platform/argocd/tests/argocd-test.sh
set -euo pipefail

DIR="$(cd "$(dirname "$0")/.." && pwd)"
ROOT="$DIR/../../../.."
HELM_IMAGE="${HELM_IMAGE:-alpine/helm:3.19.0@sha256:aef9b56f64e866207d9591d0abd8f6d767b36aadd12edf68f8a719716d9d29c9}"
CHART_URL="https://github.com/argoproj/argo-helm/releases/download/argo-cd-10.20.13/argo-cd-10.20.13.tgz"
CHART_SHA256="189bfb67c3868610b188177e3d0d3849ffcf0241c390aef504a2609f4f3e9c9c"
# Same image the chart runs; its CLI makes the bcrypt hash and logs in.
ARGOCD_IMAGE=$(sed -n 's/^    tag: \(v.*\)/quay.io\/argoproj\/argocd:\1/p' "$DIR/values.yaml")
PASSWORD="ci-only-password-1234"
# shellcheck source=../../../tests/lib-k3s.sh
source "$DIR/../../tests/lib-k3s.sh"

WORK=$(mktemp -d)
start_k3s
trap 'rm -rf "$WORK"; docker rm -f "$K3S_NAME" >/dev/null 2>&1 || true' EXIT

# ---------------------------------------------------------------------------
# 1. argocd-secret first, shaped like the one seal-secrets.sh makes, then the
# chart. The CRDs are large, so apply server-side.
# ---------------------------------------------------------------------------
k apply -f - < "$DIR/namespace.yaml" >/dev/null
HASH=$(docker run --rm "$ARGOCD_IMAGE" argocd account bcrypt --password "$PASSWORD")
k create secret generic argocd-secret -n argocd \
    --from-literal=admin.password="$HASH" \
    --from-literal=admin.passwordMtime="$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
    --from-literal=server.secretkey="$(openssl rand -base64 32)" \
    --dry-run=client -o yaml \
  | k label --local -f - app.kubernetes.io/part-of=argocd -o yaml \
  | k apply -f - >/dev/null

curl -sSLo "$WORK/chart.tgz" "$CHART_URL"
echo "$CHART_SHA256  $WORK/chart.tgz" | sha256sum -c - >/dev/null || fail "chart checksum mismatch"
docker run --rm -v "$WORK:/w" -v "$DIR:/v" "$HELM_IMAGE" \
  template argocd /w/chart.tgz -n argocd -f /v/values.yaml > "$WORK/argocd.yaml"
k apply --server-side -n argocd -f - < "$WORK/argocd.yaml" >/dev/null
for d in deploy/argocd-server deploy/argocd-repo-server deploy/argocd-redis statefulset/argocd-application-controller; do
  k -n argocd rollout status "$d" --timeout=300s >/dev/null || { k -n argocd get pods,events | tail -30; fail "$d not running"; }
done
pass "Argo CD running under Pod Security restricted"

# ---------------------------------------------------------------------------
# 2. Login through the server's own API with the CLI inside the server pod.
# Its root filesystem is read-only, so the CLI config goes to /tmp.
# ---------------------------------------------------------------------------
login() {
  k -n argocd exec deploy/argocd-server -- argocd login localhost:8080 --plaintext \
    --username admin --password "$1" --config /tmp/cli.yaml >/dev/null 2>&1
}
ok=""
for _ in $(seq 1 20); do login "$PASSWORD" && { ok=1; break; }; sleep 3; done
[[ -n $ok ]] || fail "admin login with the right password failed"
login "wrong-password" && fail "admin login with a wrong password worked"
pass "admin login works with the sealed-style hash; wrong password refused"

# ---------------------------------------------------------------------------
# 3. Ingress: right host, TLS, certificate requested from cert-manager.
# ---------------------------------------------------------------------------
ING=$(k -n argocd get ingress argocd-server -o jsonpath='{.spec.rules[0].host} {.spec.tls[0].secretName} {.metadata.annotations.cert-manager\.io/cluster-issuer}')
[[ $ING == "argocd.edurima.com argocd-server-tls letsencrypt" ]] || fail "unexpected Ingress: $ING"
pass "Ingress for argocd.edurima.com with a letsencrypt certificate"

# ---------------------------------------------------------------------------
# 4. Self-management with the same chart and values. The real Application
# reads values.yaml from the private repo; here they are inlined, so the
# test needs no repository credentials.
# ---------------------------------------------------------------------------
{
  cat <<'YAML'
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata: {name: argocd, namespace: argocd}
spec:
  project: default
  source:
    repoURL: https://argoproj.github.io/argo-helm
    chart: argo-cd
    targetRevision: 10.20.13
    helm:
      releaseName: argocd
      values: |
YAML
  sed 's/^/        /' "$DIR/values.yaml"
  cat <<'YAML'
  destination: {server: "https://kubernetes.default.svc", namespace: argocd}
  syncPolicy:
    automated: {prune: true, selfHeal: true}
    syncOptions: [ServerSideApply=true]
YAML
} > "$WORK/self.yaml"
# Argo CD creates the "default" project moments after it starts. An Application
# applied before that stays in InvalidSpecError, so wait for the project.
for _ in $(seq 1 60); do
  k -n argocd get appproject default >/dev/null 2>&1 && break
  sleep 2
done
k -n argocd get appproject default >/dev/null || fail "the default project was never created"
k apply -f - < "$WORK/self.yaml" >/dev/null
# No Ingress controller runs here, so the Ingress never gets an address and
# Argo CD keeps it "Progressing". Every other resource must be Healthy.
unhealthy() {
  k -n argocd get application argocd -o jsonpath='{range .status.resources[*]}{.kind}/{.name}={.health.status}{"\n"}{end}' \
    | grep -v '^Ingress/' | grep -v '=Healthy$' | grep -v '=$' || true
}
STATUS=""; BAD="?"
for _ in $(seq 1 90); do
  STATUS=$(k -n argocd get application argocd -o jsonpath='{.status.sync.status}' 2>/dev/null || true)
  BAD=$(unhealthy)
  [[ $STATUS == Synced && -z $BAD ]] && break; sleep 4
done
[[ $STATUS == Synced && -z $BAD ]] || { k -n argocd get application argocd -o yaml | tail -40; fail "self-managed app is $STATUS, not healthy: $BAD"; }
login "$PASSWORD" || fail "login broken after Argo CD synced itself"
pass "Argo CD manages itself: Synced, all workloads Healthy, login still works"

# ---------------------------------------------------------------------------
# 5. The real Application (private repo) is valid against the CRD. Delete
# is not needed: a server dry-run never changes the stored object.
# ---------------------------------------------------------------------------
k apply --dry-run=server -f - < "$ROOT/infra/argocd/apps/argocd.yaml" >/dev/null || fail "apps/argocd.yaml rejected"
pass "infra/argocd/apps/argocd.yaml accepted"
