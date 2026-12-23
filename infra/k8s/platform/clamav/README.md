# `infra/k8s/platform/clamav`

## Purpose
Scan files that students upload before anyone on our team opens them (#152). Today that is the screenshot of an InstaPay transfer.

## Features
- **ClamAV 1.4 LTS** (`clamav/clamav-debian`, multi-arch, pinned by digest). `clamav/clamav` has no ARM image, and our node is ARM.
- **One instance for staging and prod.** All signatures live in memory (about 1 GiB), too much to pay twice on one node.
- **Signatures** come from the image at start, so a restart works without internet. The `freshclam` sidecar downloads new ones twice a day and `clamd` loads them within 10 minutes. Scans wait a few seconds during the load.
- **Network:** clamd has no login. Only the `worker` pods of `staging` and `prod` may connect. The pod itself reaches DNS and public HTTPS only.
- **Pod security:** "restricted", non-root, read-only root filesystem, no capabilities.
- **Nothing is stored:** files arrive over TCP, are scanned in memory or in a temporary volume, and are gone.

## Files
```
clamav/
└── clamav.yaml   Namespace, ConfigMap, Deployment, Service, NetworkPolicy
```

## Install
Argo CD applies it (`infra/argocd/apps/clamav.yaml`). By hand: `kubectl apply -f clamav.yaml`. After a config change, bump `edurima.com/config-version` in the Deployment.

## Connections
- **Used by:** the worker, with `ANTIVIRUS_BACKEND=clamd` and `CLAMD_HOST=clamav.clamav.svc.cluster.local`.
- **Code:** `apps/api/src/edurima/adapters/clamav.py`, behind the port in `core/antivirus.py`.

## Data
Virus signatures only, in a volume that is deleted with the pod.

## When it is down
Uploads still work and the student sees "We're checking the file". The scan job retries, and admins cannot open the screenshot until it passes. Payments can still be confirmed by the transaction reference.

| Symptom | Check | Fix |
| --- | --- | --- |
| Screenshots stay "Being scanned" | `kubectl -n clamav get pods`, worker logs for `clamd:` | Restart: `kubectl -n clamav rollout restart deploy/clamav` |
| `clamd` restarts in a loop after an update | `kubectl -n clamav logs deploy/clamav -c clamd` | Delete the pod: it starts from the image's signatures |
| `OOMKilled` | `kubectl -n clamav describe pod` | The signatures grew: raise the memory limit |

## How to test
`infra/argocd/tests/root-test.sh` sends the harmless EICAR test file and a clean text from a pod labelled `worker`, and checks that another pod gets no answer. For the API adapter against a real scanner: `docker compose --profile antivirus up -d clamav`, then `CLAMD_TEST_PORT=3310 uv run pytest tests/core/test_antivirus.py` in `apps/api`.
