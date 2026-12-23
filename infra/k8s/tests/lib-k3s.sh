# lib-k3s.sh: shared helpers for tests that need a real, throwaway k3s.
# Source it, then call start_k3s. The container is removed on exit.
#   source infra/k8s/tests/lib-k3s.sh; start_k3s; k get nodes

# Pinned k3s v1.33.13+k3s2, the same distribution and minor as production.
K3S_IMAGE="${K3S_IMAGE:-rancher/k3s:v1.33.13-k3s2@sha256:ada5ff2e138120efe877f76d514dedda65b304122112b982eab532732c028c89}"
K3S_NAME="edurima-k3s-test-$$"

LIB_K3S_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Run kubectl inside the k3s container (stdin passes through for `apply -f -`).
k() { docker exec -i "$K3S_NAME" kubectl "$@"; }
pass() { echo "PASS  $*"; }
fail() { echo "FAIL  $*"; exit 1; }

# Start k3s without Traefik and metrics-server, and wait until the node and
# CoreDNS are ready. The API answers before the node registers and before
# CoreDNS is deployed, so wait for each object to exist first.
start_k3s() {
  trap 'docker rm -f "$K3S_NAME" >/dev/null 2>&1 || true' EXIT
  # "/" is made a shared mount first, as on a real node (and as k3d does):
  # pods that mount a host path with mount propagation, like node-exporter
  # (#116), fail to start in a container otherwise.
  docker run -d --name "$K3S_NAME" --privileged --tmpfs /run --tmpfs /var/run \
    --entrypoint /bin/sh "$K3S_IMAGE" \
    -c 'mount --make-rshared / && exec /bin/k3s server --disable=traefik --disable=metrics-server' >/dev/null
  for _ in $(seq 1 90); do
    k get node -o name 2>/dev/null | grep -q node && k -n kube-system get deploy coredns >/dev/null 2>&1 && break
    sleep 2
  done
  k wait --for=condition=Ready node --all --timeout=120s >/dev/null
  k -n kube-system wait --for=condition=Available deploy/coredns --timeout=120s >/dev/null
  # As on the real cluster, the priority classes come before everything else:
  # a pod that names a missing class is rejected (#298).
  k apply -f - < "$LIB_K3S_DIR/../platform/namespaces/priority-classes.yaml" >/dev/null
}
