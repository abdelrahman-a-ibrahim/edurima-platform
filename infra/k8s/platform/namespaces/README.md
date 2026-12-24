# `infra/k8s/platform/namespaces`

## Purpose
Isolates the `staging` and `prod` environments on the shared k3s node (#55) and stops any container from escalating privileges (#144). A bug or a compromised pod in staging cannot touch students' data in prod.

## Features
- **Pod Security Standards `restricted`, enforced** on both namespaces (built-in admission, no extra controller). Privileged pods, root, host namespaces or paths, added capabilities and pods without a seccomp profile are rejected. `audit` and `warn` are set too, so `kubectl` prints the failing rule. The version is pinned to `v1.33`, so a k3s upgrade cannot change the rules without a reviewed commit. Kyverno (#145) adds our own rules on top.
- **ResourceQuota per namespace.** Caps CPU requests, memory requests and limits, pods, volumes and storage. Because the quota names `requests.cpu`, `requests.memory` and `limits.memory`, a pod that leaves one out is rejected (`must specify ...`). No LoadBalancer or NodePort services are allowed: traffic enters only through the ingress controller.
- **Default-deny NetworkPolicies**, then explicit allows:

  | Policy | Allows |
  | --- | --- |
  | `default-deny` | Nothing in or out, for every pod |
  | `allow-dns` | Egress to CoreDNS on 53 |
  | `allow-egress-same-namespace` | Egress to pods in the same namespace (the target still needs an ingress rule) |
  | `allow-egress-internet` | api, worker, web: egress to public IPs on 443 and 587. Private ranges and `169.254.0.0/16` (cloud metadata) are excluded |
  | `allow-ingress-controller` | Traefik (kube-system) to api and web on `http` |
  | `allow-jitsi-events` | Prosody (jitsi, jitsi-staging) to api on `http`: attendance events (#302) |
  | `allow-worker-to-clamav` | worker to ClamAV on 3310: scans of uploaded files (#152) |
  | `allow-web-to-api` | web to api on `http`, same namespace |
  | `valkey` (in its manifest) | api and worker to Valkey on 6379 |

  Nothing allows traffic from another namespace except the ingress controller, DNS, Prometheus and Prosody, so staging cannot reach prod.

- **Priority classes** (`priority-classes.yaml`, #298), cluster-wide. When the node runs short, lower classes go first:

  | Class | Pods |
  | --- | --- |
  | `edurima-critical` | prod api, web, Postgres, PgBouncer |
  | `edurima-platform` (the default) | everything that names no class: Argo CD, cert-manager, Kyverno, Prometheus, Alertmanager, Valkey, the worker, Jitsi |
  | `edurima-best-effort` | all of staging except Valkey, Loki, Alloy, Grafana, Trivy |

  Traefik and CoreDNS keep Kubernetes' own, higher `system-*` classes. Priority does not affect CPU sharing: that follows the CPU requests (see the budget in `infra/README.md`).

### Why no container LimitRange
A LimitRange with `max` and no `default` makes Kubernetes fill in the max as the default limit. Pods without limits would then be admitted silently instead of rejected, and every such pod would get the largest allowed size. The quota rejects them instead, which forces each chart to state its real needs. The only LimitRange caps the size of one volume.

## Files
```
namespaces/
├── namespaces.yaml          staging and prod, Pod Security labels
├── priority-classes.yaml    Eviction order for the whole cluster (#298)
├── quota-staging.yaml       ResourceQuotas and volume LimitRange for staging
├── quota-prod.yaml          ResourceQuotas and volume LimitRange for prod
├── network-policies.yaml    Default deny and allow rules, applied into each namespace
└── tests/cluster-test.sh    Proves the rules on a throwaway k3s
```

## Install
Argo CD will apply these when the app-of-apps lands (#57). Apply them before anything else in the namespaces. By hand:
```bash
kubectl apply -f priority-classes.yaml -f namespaces.yaml -f quota-staging.yaml -f quota-prod.yaml
kubectl apply -n staging -f network-policies.yaml
kubectl apply -n prod -f network-policies.yaml
```

## Config
| | staging | prod | Sized for |
| --- | --- | --- | --- |
| `requests.cpu` | 1 | 3 | Chart requests 100m per pod (less in staging); no CPU limits |
| `requests.memory` | 2Gi | 5Gi | api and web at max replicas, worker, job, surge, Valkey, Postgres |
| `limits.memory` | 4Gi | 9Gi | Same pods at their limits; the node overcommits limits, not requests |
| `pods` | 15 | 30 | |
| volumes / storage | 4 / 10Gi | 6 / 40Gi | Postgres data and WAL (#63) |
| max one volume | 8Gi | 30Gi | |

Raise the numbers here when a component grows; `kubectl describe quota -n prod` shows current use.

## Connections
- **Chart:** `infra/k8s/charts/app` labels pods `app.kubernetes.io/name: <release>` (`api`, `web`, `worker`) and names the container port `http`. The policies match on both.
- **Next:** Postgres (#63) brings its own ingress rule for api, worker and the migration job. Prometheus (#116) and Cloudflare Tunnel (#142) will add allow rules when they land.

## How to test
Needs Docker. Starts k3s v1.33 in a container, applies everything and checks every criterion, including which pod is removed when memory requests fill the node:
```bash
infra/k8s/platform/namespaces/tests/cluster-test.sh
```
CI runs it in the `infra` workflow (`namespaces` job).
