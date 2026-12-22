#!/usr/bin/env bash
# seal.sh: turn a git-ignored env file into a SealedSecret that is safe to
# commit (#54). Only the controller in the cluster can decrypt it.
#
# Usage: seal.sh <namespace> <secret-name> <env-file> <output.yaml>
#   e.g. seal.sh prod edurima-api .secrets/prod-edurima-api.env \
#          infra/k8s/values/prod/edurima-api.sealed.yaml
# The env file holds KEY=value lines. Keep it under .secrets/ (git-ignored)
# and delete it once the sealed file is committed.
#
# Sealing key: uses infra/k8s/platform/sealed-secrets/pub-cert.pem when it
# exists (offline, no cluster access needed), otherwise asks the controller.
# Override with CERT=/path/to/cert.pem.
set -euo pipefail

# ---------------------------------------------------------------------------
# Arguments and tools.
# ---------------------------------------------------------------------------
[[ $# -eq 4 ]] || { sed -n '5,8p' "$0"; exit 2; }
NS=$1; NAME=$2; ENV_FILE=$3; OUT=$4
command -v kubeseal >/dev/null || { echo "kubeseal missing: brew install kubeseal"; exit 1; }
command -v kubectl >/dev/null || { echo "kubectl missing: brew install kubectl"; exit 1; }
[[ -f "$ENV_FILE" ]] || { echo "Env file not found: $ENV_FILE"; exit 1; }

# Refuse an env file that git would track: it holds plaintext secrets.
if git ls-files --error-unmatch "$ENV_FILE" >/dev/null 2>&1 || ! git check-ignore -q "$ENV_FILE" 2>/dev/null; then
  echo "Refusing: $ENV_FILE is not git-ignored. Move it under .secrets/."; exit 1
fi

# ---------------------------------------------------------------------------
# Pick the public certificate (offline) or fall back to the live controller.
# ---------------------------------------------------------------------------
DEFAULT_CERT="$(dirname "$0")/pub-cert.pem"
CERT="${CERT:-}"
[[ -z "$CERT" && -f "$DEFAULT_CERT" ]] && CERT="$DEFAULT_CERT"
CERT_ARGS=()
[[ -n "$CERT" ]] && CERT_ARGS=(--cert "$CERT")

# ---------------------------------------------------------------------------
# Build the Secret in memory (never written to disk) and seal it. The default
# "strict" scope binds it to this name and namespace: copying the sealed file
# to another namespace or renaming it makes it undecryptable.
# ---------------------------------------------------------------------------
kubectl create secret generic "$NAME" --namespace "$NS" \
    --from-env-file "$ENV_FILE" --dry-run=client -o yaml \
  | kubeseal --format yaml "${CERT_ARGS[@]}" > "$OUT"

echo "Sealed $NS/$NAME -> $OUT"
echo "Commit $OUT, then delete $ENV_FILE."
