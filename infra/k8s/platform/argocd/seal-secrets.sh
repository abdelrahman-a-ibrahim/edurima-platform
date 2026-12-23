#!/usr/bin/env bash
# seal-secrets.sh: make Argo CD's two sealed Secrets (#56). Owner runs it
# once per cluster, after the sealed-secrets controller (#54) is installed.
#
#   infra/k8s/platform/argocd/seal-secrets.sh admin   # admin password
#   infra/k8s/platform/argocd/seal-secrets.sh repo    # git read-only key
#
# admin: asks for the password at a hidden prompt (never on the command line
#   or in shell history), stores only its bcrypt hash, plus a random server
#   key, in argocd-secret.sealed.yaml.
# repo:  makes a new SSH key pair in a temporary folder, seals the private key
#   as the repository Secret, prints the public key to add as a READ-ONLY
#   deploy key on GitHub, then deletes the private key from disk.
# Needs: kubectl, kubeseal, uv (for bcrypt), ssh-keygen. Commit the
# *.sealed.yaml files it writes; nothing else leaves this machine.
set -euo pipefail

# ---------------------------------------------------------------------------
# Paths, tools and the sealing certificate (offline when pub-cert.pem exists,
# as in seal.sh).
# ---------------------------------------------------------------------------
DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_URL="git@github.com:abdelrahman-a-ibrahim/edurima-platform.git"
CERT="${CERT:-$DIR/../sealed-secrets/pub-cert.pem}"
CERT_ARGS=()
[[ -f "$CERT" ]] && CERT_ARGS=(--cert "$CERT")
for tool in kubectl kubeseal; do
  command -v "$tool" >/dev/null || { echo "$tool missing: brew install $tool"; exit 1; }
done

# Seal a Secret manifest read from stdin into the given file.
seal() { kubeseal --format yaml "${CERT_ARGS[@]}" > "$1"; echo "Wrote $1. Commit it."; }

case "${1:-}" in
# ---------------------------------------------------------------------------
# admin: bcrypt hash of a password typed at a hidden prompt.
# ---------------------------------------------------------------------------
admin)
  command -v uv >/dev/null || { echo "uv missing: brew install uv"; exit 1; }
  read -rsp "New Argo CD admin password (16+ characters): " pw; echo
  read -rsp "Repeat it: " pw2; echo
  [[ "$pw" == "$pw2" ]] || { echo "Passwords differ."; exit 1; }
  [[ ${#pw} -ge 16 ]] || { echo "Use at least 16 characters."; exit 1; }
  # The password reaches Python on stdin, not as an argument (not in ps).
  hash=$(printf '%s' "$pw" | uv run -q --no-project --with bcrypt python3 -c \
    'import sys, bcrypt; print(bcrypt.hashpw(sys.stdin.buffer.read(), bcrypt.gensalt(12)).decode())')
  unset pw pw2
  kubectl create secret generic argocd-secret -n argocd \
      --from-literal=admin.password="$hash" \
      --from-literal=admin.passwordMtime="$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
      --from-literal=server.secretkey="$(openssl rand -base64 32)" \
      --dry-run=client -o yaml \
    | kubectl label --local -f - app.kubernetes.io/part-of=argocd -o yaml \
    | seal "$DIR/argocd-secret.sealed.yaml"
  ;;
# ---------------------------------------------------------------------------
# repo: a dedicated SSH key that can only read this repository.
# ---------------------------------------------------------------------------
repo)
  tmp=$(mktemp -d)
  trap 'rm -rf "$tmp"' EXIT
  ssh-keygen -q -t ed25519 -N "" -C "argocd-edurima" -f "$tmp/key"
  kubectl create secret generic repo-edurima-platform -n argocd \
      --from-literal=type=git --from-literal=url="$REPO_URL" \
      --from-file=sshPrivateKey="$tmp/key" --dry-run=client -o yaml \
    | kubectl label --local -f - argocd.argoproj.io/secret-type=repository -o yaml \
    | seal "$DIR/repo-edurima-platform.sealed.yaml"
  echo
  echo "Add this public key on GitHub as a deploy key, with write access OFF:"
  echo "  Repository settings > Deploy keys > Add deploy key"
  echo
  cat "$tmp/key.pub"
  ;;
*)
  sed -n '5,6p' "$0"; exit 2
  ;;
esac
