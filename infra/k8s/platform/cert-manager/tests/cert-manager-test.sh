#!/usr/bin/env bash
# cert-manager-test.sh: prove the certificate setup (#53) on a real k3s.
#   1. cert-manager installs from our values in a "restricted" namespace.
#   2. Both Let's Encrypt ClusterIssuers are accepted by the webhook, and
#      letsencrypt-staging registers its ACME account (needs internet).
#   3. The api Ingress, rendered from the app chart with the prod values,
#      gets a Certificate and a TLS Secret automatically. A local CA issuer
#      stands in for Let's Encrypt here; only the annotation value differs.
#   4. A certificate for an edurima.com name through letsencrypt-staging is
#      solved with DNS-01 via the Cloudflare solver (a Challenge appears).
#   5. A name outside edurima.com finds no solver and is never attempted.
# Usage (needs Docker):  infra/k8s/platform/cert-manager/tests/cert-manager-test.sh
set -euo pipefail

DIR="$(cd "$(dirname "$0")/.." && pwd)"
K8S="$DIR/../.."
HELM_IMAGE="${HELM_IMAGE:-alpine/helm:3.19.0@sha256:aef9b56f64e866207d9591d0abd8f6d767b36aadd12edf68f8a719716d9d29c9}"
CHART_URL="https://charts.jetstack.io/charts/cert-manager-v1.22.0.tgz"
CHART_SHA256="32282a777ad6a5719960dc9792877520bfa209dd5344e27f642860f28bd19301"
# shellcheck source=../../../tests/lib-k3s.sh
source "$DIR/../../tests/lib-k3s.sh"

WORK=$(mktemp -d)
start_k3s
trap 'rm -rf "$WORK"; docker rm -f "$K3S_NAME" >/dev/null 2>&1 || true' EXIT

# ---------------------------------------------------------------------------
# 1. cert-manager from the pinned chart. The CRDs are large, so apply
# server-side, then wait for all three deployments.
# ---------------------------------------------------------------------------
curl -sSLo "$WORK/chart.tgz" "$CHART_URL"
echo "$CHART_SHA256  $WORK/chart.tgz" | sha256sum -c - >/dev/null || fail "chart checksum mismatch"
k apply -f - < "$DIR/namespace.yaml" >/dev/null
docker run --rm -v "$WORK:/w" -v "$DIR:/v" "$HELM_IMAGE" \
  template cert-manager /w/chart.tgz -n cert-manager -f /v/values.yaml > "$WORK/cert-manager.yaml"
k apply --server-side -n cert-manager -f - < "$WORK/cert-manager.yaml" >/dev/null
for d in cert-manager cert-manager-webhook cert-manager-cainjector; do
  k -n cert-manager rollout status "deploy/$d" --timeout=180s >/dev/null || fail "$d not running"
done
pass "cert-manager running under Pod Security restricted"

# The webhook may need a few seconds after its rollout before it answers,
# so retry the first apply.
apply_retry() {
  for i in $(seq 1 30); do
    k apply -f - < "$1" >/dev/null 2>&1 && return 0
    [[ $i == 30 ]] && fail "not accepted: $(k apply -f - < "$1" 2>&1)"
    sleep 3
  done
}

# ---------------------------------------------------------------------------
# 2. Issuers. The prod issuer is only dry-run: no real account is created
# from CI. The staging issuer must register its ACME account. The issuer
# checks that the token Secret exists, so a fake token stands in for the
# sealed one: Cloudflare rejects it, so nothing can ever be written to DNS.
# ---------------------------------------------------------------------------
k -n cert-manager create secret generic cloudflare-api-token --from-literal=api-token=ci-fake-token >/dev/null
apply_retry "$DIR/cluster-issuers.yaml"
k apply --dry-run=server -f - < "$DIR/cluster-issuers.yaml" >/dev/null || fail "issuers rejected"
k delete clusterissuer letsencrypt >/dev/null
k wait clusterissuer/letsencrypt-staging --for=condition=Ready --timeout=120s >/dev/null \
  || fail "letsencrypt-staging not ready: $(k get clusterissuer letsencrypt-staging -o jsonpath='{.status.conditions[0].message}')"
pass "issuers accepted, letsencrypt-staging ACME account registered"

# ---------------------------------------------------------------------------
# 3. Local CA chain: self-signed root, then a CA issuer named "test-ca".
# ---------------------------------------------------------------------------
cat > "$WORK/ca.yaml" <<'YAML'
apiVersion: cert-manager.io/v1
kind: ClusterIssuer
metadata: {name: selfsigned}
spec: {selfSigned: {}}
---
apiVersion: cert-manager.io/v1
kind: Certificate
metadata: {name: test-root, namespace: cert-manager}
spec:
  isCA: true
  commonName: edurima-test-root
  secretName: test-root
  issuerRef: {name: selfsigned, kind: ClusterIssuer}
---
apiVersion: cert-manager.io/v1
kind: ClusterIssuer
metadata: {name: test-ca}
spec: {ca: {secretName: test-root}}
YAML
k apply -f - < "$WORK/ca.yaml" >/dev/null
k wait clusterissuer/test-ca --for=condition=Ready --timeout=60s >/dev/null || fail "test CA not ready"

# The real prod api Ingress, with only the issuer name swapped. No Ingress
# controller runs in this k3s: cert-manager watches Ingress objects itself.
k apply -f - < "$K8S/platform/namespaces/namespaces.yaml" >/dev/null
docker run --rm -v "$K8S:/k" -w /k "$HELM_IMAGE" \
  template api charts/app -f values/prod/api.yaml -n prod -s templates/ingress.yaml \
  | sed 's|cert-manager.io/cluster-issuer: letsencrypt$|cert-manager.io/cluster-issuer: test-ca|' > "$WORK/ingress.yaml"
grep -q "cluster-issuer: test-ca" "$WORK/ingress.yaml" || fail "issuer annotation not found in the rendered Ingress"
SECRET=$(sed -n 's/^ *secretName: //p' "$WORK/ingress.yaml" | head -1)
k apply -n prod -f - < "$WORK/ingress.yaml" >/dev/null
for _ in $(seq 1 30); do k -n prod get certificate "$SECRET" >/dev/null 2>&1 && break; sleep 2; done
k -n prod wait "certificate/$SECRET" --for=condition=Ready --timeout=90s >/dev/null || fail "Ingress certificate not issued"
k -n prod get secret "$SECRET" -o jsonpath='{.data.tls\.crt}' | grep -q . || fail "TLS Secret empty"
DNS=$(k -n prod get certificate "$SECRET" -o jsonpath='{.spec.dnsNames[0]}')
[[ $DNS == api.edurima.com ]] || fail "certificate is for '$DNS', not api.edurima.com"
pass "api Ingress got a certificate for api.edurima.com in Secret $SECRET"

# ---------------------------------------------------------------------------
# 4 and 5. Solver selection, through the real staging ACME directory. No
# Cloudflare token exists here, so the DNS-01 Challenge appears and then
# waits on the missing Secret: that is the proof the Cloudflare solver was
# chosen. Nothing is ever written to DNS.
# ---------------------------------------------------------------------------
cat > "$WORK/acme.yaml" <<'YAML'
apiVersion: cert-manager.io/v1
kind: Certificate
metadata: {name: in-zone, namespace: prod}
spec:
  secretName: in-zone
  dnsNames: [ci-test.edurima.com]
  issuerRef: {name: letsencrypt-staging, kind: ClusterIssuer}
---
apiVersion: cert-manager.io/v1
kind: Certificate
metadata: {name: out-of-zone, namespace: prod}
spec:
  secretName: out-of-zone
  dnsNames: [ci-test.example.org]
  issuerRef: {name: letsencrypt-staging, kind: ClusterIssuer}
YAML
k apply -f - < "$WORK/acme.yaml" >/dev/null
TYPE=""
for _ in $(seq 1 60); do
  TYPE=$(k -n prod get challenges -o jsonpath='{range .items[?(@.spec.dnsName=="ci-test.edurima.com")]}{.spec.type}{end}' 2>/dev/null || true)
  [[ -n $TYPE ]] && break; sleep 2
done
[[ $TYPE == DNS-01 ]] || fail "no DNS-01 challenge for ci-test.edurima.com (got '$TYPE')"
SOLVER=$(k -n prod get challenges -o jsonpath='{range .items[?(@.spec.dnsName=="ci-test.edurima.com")]}{.spec.solver.dns01.cloudflare.apiTokenSecretRef.name}{end}')
[[ $SOLVER == cloudflare-api-token ]] || fail "challenge does not use the Cloudflare token (got '$SOLVER')"
pass "edurima.com name solved by DNS-01 with the Cloudflare token"

# The out-of-zone order must end "errored" (no solver matches) without
# creating any Challenge.
STATE=""
for _ in $(seq 1 60); do
  STATE=$(k -n prod get orders -o jsonpath='{range .items[*]}{.metadata.name}={.status.state}{"\n"}{end}' | sed -n 's/^out-of-zone-.*=//p')
  [[ $STATE == errored ]] && break; sleep 2
done
[[ $STATE == errored ]] || fail "out-of-zone order is '$STATE', expected errored"
OUT=$(k -n prod get challenges -o jsonpath='{range .items[?(@.spec.dnsName=="ci-test.example.org")]}{.metadata.name}{end}')
[[ -z $OUT ]] || fail "a challenge was created for a name outside edurima.com"
pass "name outside edurima.com has no solver"
