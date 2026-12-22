#!/usr/bin/env bash
# cluster-test.sh: prove the Sealed Secrets flow (#54) on a real k3s.
#   1. The controller installs from our values and runs under its limits.
#   2. seal.sh turns an env file into a SealedSecret offline, from the
#      public certificate only.
#   3. The committed file becomes a working Secret with the right value in a
#      Pod Security "restricted" namespace.
#   4. The same file applied to another namespace is NOT decrypted.
# Needs Docker, kubeseal and kubectl (kubectl only builds YAML locally).
set -euo pipefail

DIR="$(cd "$(dirname "$0")/.." && pwd)"
ROOT="$(cd "$DIR/../../../.." && pwd)"
HELM_IMAGE="${HELM_IMAGE:-alpine/helm:3.19.0@sha256:aef9b56f64e866207d9591d0abd8f6d767b36aadd12edf68f8a719716d9d29c9}"
CHART_URL="https://github.com/bitnami/sealed-secrets/releases/download/helm-v2.22.0/sealed-secrets-2.22.0.tgz"
CHART_SHA256="1ed23bb224652aa6c8477979d4bddccd207205b27b12b120f62f360890c80606"
# shellcheck source=../../../tests/lib-k3s.sh
source "$DIR/../../tests/lib-k3s.sh"

# Scratch space for the chart, the env file and the sealed output. The env
# file must be git-ignored for seal.sh, so it lives under .secrets/.
WORK=$(mktemp -d)
mkdir -p "$ROOT/.secrets"
ENV_FILE="$ROOT/.secrets/ci-test-$$.env"
cleanup() { rm -rf "$WORK" "$ENV_FILE"; docker rm -f "$K3S_NAME" >/dev/null 2>&1 || true; }

start_k3s
trap cleanup EXIT

# ---------------------------------------------------------------------------
# 1. Install the controller from the pinned chart and our values. helm
# template leaves CRDs out unless asked (helm install adds them itself).
# ---------------------------------------------------------------------------
curl -sSLo "$WORK/chart.tgz" "$CHART_URL"
echo "$CHART_SHA256  $WORK/chart.tgz" | sha256sum -c - >/dev/null || fail "chart checksum mismatch"
docker run --rm -v "$WORK:/w" -v "$DIR:/v" "$HELM_IMAGE" \
  template sealed-secrets /w/chart.tgz -n kube-system -f /v/values.yaml --include-crds > "$WORK/controller.yaml"
k apply -n kube-system -f - < "$WORK/controller.yaml" >/dev/null
k -n kube-system rollout status deploy/sealed-secrets-controller --timeout=180s >/dev/null
pass "controller running"

# The environment namespaces with their Pod Security labels (#55, #144).
k apply -f - < "$DIR/../namespaces/namespaces.yaml" >/dev/null

# ---------------------------------------------------------------------------
# 2. Seal offline: export only the public certificate, as pub-cert.pem would.
# ---------------------------------------------------------------------------
for _ in $(seq 1 30); do
  k -n kube-system get secret -l sealedsecrets.bitnami.com/sealed-secrets-key -o name | grep -q . && break; sleep 2
done
k -n kube-system get secret -l sealedsecrets.bitnami.com/sealed-secrets-key \
  -o jsonpath='{.items[0].data.tls\.crt}' | base64 -d > "$WORK/cert.pem"
printf 'DATABASE_PASSWORD=ci-%s\n' "$$" > "$ENV_FILE"
(cd "$ROOT" && CERT="$WORK/cert.pem" "$DIR/seal.sh" prod demo ".secrets/ci-test-$$.env" "$WORK/demo.sealed.yaml") >/dev/null
grep -q "ci-$$" "$WORK/demo.sealed.yaml" && fail "plaintext found in sealed file"
pass "sealed offline, no plaintext in output"

# ---------------------------------------------------------------------------
# 3. Apply the sealed file: the controller must create the Secret.
# ---------------------------------------------------------------------------
k apply -f - < "$WORK/demo.sealed.yaml" >/dev/null
for _ in $(seq 1 30); do k -n prod get secret demo >/dev/null 2>&1 && break; sleep 2; done
GOT=$(k -n prod get secret demo -o jsonpath='{.data.DATABASE_PASSWORD}' | base64 -d)
[[ "$GOT" == "ci-$$" ]] && pass "Secret decrypted with the right value" || fail "wrong or missing value"

# ---------------------------------------------------------------------------
# 4. Same file in staging: strict scope must refuse to decrypt it.
# ---------------------------------------------------------------------------
sed 's/namespace: prod/namespace: staging/' "$WORK/demo.sealed.yaml" | k apply -f - >/dev/null
sleep 10
k -n staging get secret demo >/dev/null 2>&1 && fail "sealed file decrypted in another namespace"
pass "copy in another namespace stays sealed"
echo "All sealed-secrets checks passed."
