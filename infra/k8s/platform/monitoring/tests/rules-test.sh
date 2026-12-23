#!/usr/bin/env bash
# -----------------------------------------------------------------------------
# Runs rules-test.yaml with promtool from the Prometheus image we deploy
# (tag and digest read from ../values.yaml). Needs Docker. Runs in CI.
# -----------------------------------------------------------------------------
set -euo pipefail
DIR=$(cd "$(dirname "$0")" && pwd)

# The image of prometheusSpec: the first tag and sha after that key.
spec=$(sed -n '/^  prometheusSpec:/,$p' "$DIR/../values.yaml")
tag=$(sed -n 's/^ *tag: *//p' <<<"$spec" | head -1)
sha=$(sed -n 's/^ *sha: *//p' <<<"$spec" | head -1)
image="quay.io/prometheus/prometheus:$tag@sha256:$sha"

# promtool wants the bare "groups:" document, not the Kubernetes object: take
# everything under "spec:" and drop its two spaces of indentation.
work=$(mktemp -d "$DIR/.work.XXXXXX")
trap 'rm -rf "$work"' EXIT
for name in security worker; do
  sed '1,/^spec:/d; s/^  //' "$DIR/../alerts-$name.yaml" >"$work/rules-$name.yaml"
done
cp "$DIR/rules-test.yaml" "$work/test.yaml"
# Readable by the image's non-root user.
chmod 755 "$work" && chmod 644 "$work"/*

docker run --rm -v "$work:/t:ro" -w /t --entrypoint /bin/promtool "$image" check rules rules-security.yaml rules-worker.yaml
docker run --rm -v "$work:/t:ro" -w /t --entrypoint /bin/promtool "$image" test rules test.yaml
