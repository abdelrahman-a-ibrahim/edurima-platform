# `infra/k8s/platform/valkey`

## Purpose
The shared, fast store behind the API's cache and rate limits (#134). Each API and worker replica keeps its counters and cached pages there, so limits hold across replicas and a cached catalog page is built once. One Valkey runs in each environment namespace.

## Features
- Valkey 9.2.2 (`valkey/valkey:9-alpine`, multi-arch, pinned by digest), the open-source fork of Redis. Clients speak the Redis protocol, so the API needs no change.
- **Memory:** `maxmemory 192mb` under a 256Mi container limit. When full, `allkeys-lru` evicts the least recently used key instead of refusing writes.
- **No persistence:** no RDB snapshots and no append-only file. A restart empties the cache and resets rate-limit counters, and nothing needs restoring.
- **Network:** a NetworkPolicy lets only the `api` and `worker` pods of the same namespace reach port 6379. Every other pod is denied, including pods in other namespaces. k3s enforces NetworkPolicies with its built-in controller.
- **Metrics** (#300): a `redis_exporter` sidecar (v1.100.0, pinned by digest) reads `INFO` over localhost and serves metrics on port 9121. The NetworkPolicy lets only Prometheus from `monitoring` reach that port. The PodMonitor and the `ValkeyDown` and `ValkeyMemoryHigh` alerts are in `../monitoring/`.
- **Pod security:** Pod Security Standards "restricted". It runs as the image's `valkey` user (999), with a read-only root filesystem, all capabilities dropped and the `RuntimeDefault` seccomp profile. It passes the Kyverno policies (#145).
- One replica with the `Recreate` strategy. A restart costs a few seconds of cold cache. The API's cache layer tolerates that.

## Files
```
valkey/
└── valkey.yaml   ConfigMap (valkey.conf), Deployment, Service, NetworkPolicy
```

## Install
Argo CD will apply it per environment when the app-of-apps lands (#57). By hand:
```bash
kubectl apply -n staging -f valkey.yaml
kubectl apply -n prod -f valkey.yaml
```
After a config change, bump `edurima.com/config-version` in the Deployment so the pod restarts with the new file.

## Connections
- **Used by:** the API and the worker through `REDIS_URL=redis://valkey:6379/0` (`infra/k8s/values/<env>/api.yaml` and `worker.yaml`). The pods are matched by the chart's `app.kubernetes.io/name` label (`api`, `worker`). A renamed release must update the NetworkPolicy.
- **Code:** `apps/api/src/edurima/core/cache/` (key-value port and rate limiter).

## Data
Only short-lived keys: cached catalog pages (30 s) and rate-limit counters (up to 1 hour), all with TTLs. No personal data beyond what the counter keys name (user ids, IP addresses), and these expire within the hour.

## Config
| Setting | Value | Why |
| --- | --- | --- |
| `maxmemory` | `192mb` | Headroom under the 256Mi limit for buffers |
| `maxmemory-policy` | `allkeys-lru` | Evict rather than fail writes; an evicted counter only resets a limit early |
| `save` / `appendonly` | off | Cache only |
| `protected-mode` | `no` | No password; the NetworkPolicy is the access control |
| Requests / limits | 50m CPU, 64Mi / 256Mi memory | No CPU limit (throttling) |

Valkey logs a warning about `vm.overcommit_memory` at start. It matters only for background saves, which are off.

A password (Valkey ACL user, `REDIS_URL` moved into the sealed Secret) can be added as defence in depth once Sealed Secrets is in place (#54).

## How to test
- CI (`infra.yml`) validates the manifest with kubeconform and applies the Kyverno resource policies for `staging` and `prod`.
- Local: run the image with the same config and point the API's cache tests at it:
  ```bash
  REDIS_URL=redis://localhost:6379/0 uv run pytest tests/core/test_cache.py
  ```
- On the cluster, check that other namespaces are denied (the pod should time out):
  ```bash
  kubectl run nc --rm -it -n default --image=busybox --restart=Never -- nc -zv -w 3 valkey.prod 6379
  ```
