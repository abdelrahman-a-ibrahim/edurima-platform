#!/usr/bin/env bash
# set-image-test.sh: the CD pin script (#62) on copies of the real values.
#   1. Every values file pins to the SHA and digest; only image lines change.
#   2. A second run changes nothing (no empty deploy commits).
#   3. Bad SHAs and digests are refused, and the file stays as it was.
#   4. The chart renders the pinned image as repository:sha@digest.
# Usage (needs Docker for step 4):  infra/k8s/scripts/tests/set-image-test.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
SCRIPT="$ROOT/infra/k8s/scripts/set-image.py"
HELM_IMAGE="${HELM_IMAGE:-alpine/helm:3.19.0@sha256:aef9b56f64e866207d9591d0abd8f6d767b36aadd12edf68f8a719716d9d29c9}"
SHA=0123456789abcdef0123456789abcdef01234567
DIGEST=sha256:$(printf '%064d' 7)
pass() { echo "PASS  $*"; }
fail() { echo "FAIL  $*"; exit 1; }

# A copy of infra/k8s next to the real one, so the chart still finds its
# values by the same relative paths.
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
cp -R "$ROOT/infra/k8s/charts" "$ROOT/infra/k8s/values" "$WORK/"

# ---------------------------------------------------------------------------
# 1 and 2. Pin, compare, pin again.
# ---------------------------------------------------------------------------
for f in "$WORK"/values/*/{api,worker,transcoder,web}.yaml; do
  [[ $(python3 "$SCRIPT" "$f" "$SHA" "$DIGEST") == changed ]] || fail "$f not changed"
  rel=${f#"$WORK"/}
  # Only tag and digest lines may differ from the original.
  extra=$(diff "$ROOT/infra/k8s/$rel" "$f" | grep '^[<>]' | grep -vE '^[<>]   (tag|digest): ' || true)
  [[ -z $extra ]] || fail "$rel: unexpected changes: $extra"
  grep -q "^  tag: $SHA$" "$f" && grep -q "^  digest: $DIGEST$" "$f" || fail "$rel not pinned"
  [[ $(python3 "$SCRIPT" "$f" "$SHA" "$DIGEST") == unchanged ]] || fail "$rel changed on rerun"
done
pass "all 8 values files pinned, only image lines changed, reruns are no-ops"

# ---------------------------------------------------------------------------
# 3. Refusals.
# ---------------------------------------------------------------------------
f="$WORK/values/staging/api.yaml"
cp "$f" "$WORK/before.yaml"
python3 "$SCRIPT" "$f" main "$DIGEST" 2>/dev/null && fail "accepted a branch name as SHA"
python3 "$SCRIPT" "$f" "$SHA" sha256:abc 2>/dev/null && fail "accepted a short digest"
printf 'replicaCount: 1\n' > "$WORK/noimage.yaml"
python3 "$SCRIPT" "$WORK/noimage.yaml" "$SHA" "$DIGEST" 2>/dev/null && fail "accepted a file without image:"
cmp -s "$f" "$WORK/before.yaml" || fail "a refused run modified the file"
pass "bad SHA, bad digest and missing image block refused"

# ---------------------------------------------------------------------------
# 4. What the cluster would run.
# ---------------------------------------------------------------------------
img=$(docker run --rm -v "$WORK:/k" -w /k "$HELM_IMAGE" \
  template api charts/app -f values/prod/api.yaml --namespace prod --show-only templates/deployment.yaml \
  | sed -n 's/^ *image: *"\{0,1\}\([^"]*\)"\{0,1\}$/\1/p' | head -1)
[[ $img == "ghcr.io/abdelrahman-a-ibrahim/edurima-api:$SHA@$DIGEST" ]] || fail "rendered image: $img"
pass "chart renders $img"
