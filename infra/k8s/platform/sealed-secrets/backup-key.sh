#!/usr/bin/env bash
# backup-key.sh: export the controller's private sealing keys (#54).
#
# Without these keys, every SealedSecret in git is unreadable after the cluster
# is lost. With them, anyone can decrypt every secret. So:
# - Never commit the output, never paste it in chat or an issue.
# - Store it in the password manager as an attachment, then delete the file.
#
# Usage: backup-key.sh [output-file]   (default: .secrets/sealed-secrets-keys.yaml)
# Needs kubectl access to the cluster. Run again after each 30-day renewal or
# keep the newest backup: it holds all keys that exist at that moment.
set -euo pipefail

OUT="${1:-.secrets/sealed-secrets-keys.yaml}"
mkdir -p "$(dirname "$OUT")"

# Refuse a target that git would track.
if ! git check-ignore -q "$OUT" 2>/dev/null; then
  echo "Refusing: $OUT is not git-ignored. Use a path under .secrets/."; exit 1
fi

# Create the file readable by the owner only, then write the keys into it.
umask 077
kubectl get secret -n kube-system -l sealedsecrets.bitnami.com/sealed-secrets-key -o yaml > "$OUT"

COUNT=$(grep -c 'sealedsecrets.bitnami.com/sealed-secrets-key' "$OUT" || true)
echo "Saved $COUNT key(s) to $OUT (mode 600)."
echo "Next: attach it to the 'Edurima sealed-secrets keys' entry in the password manager, then: rm $OUT"
