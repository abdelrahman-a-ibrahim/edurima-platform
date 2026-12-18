# `infra/k8s/platform/kyverno`

## Purpose
Admission policies for the cluster (#145). Kyverno checks every pod before it starts. It turns away pods that break our security baseline, and it checks that our images were built and signed by our own CI.

## Features
| Policy | Type | Scope | Action |
|---|---|---|---|
| `disallow-privileged-containers` | `ValidatingPolicy` | every namespace except `kube-system` and `kyverno` | **Deny** a pod if any container, init container or ephemeral container sets `privileged: true` |
| `require-requests-and-memory-limits` | `ValidatingPolicy` | `staging`, `prod` | **Deny** a pod if a container or init container has no `requests.cpu`, `requests.memory` or `limits.memory`. A CPU limit is not required: it causes throttling (see the chart README) |
| `verify-edurima-images` | `ImageValidatingPolicy` | `staging`, `prod`, images `ghcr.io/abdelrahman-a-ibrahim/edurima-*` | **Audit** for now. Checks the keyless cosign signature from `images.yml` on `main` (#148) and the SPDX SBOM attestation. Also rewrites tags to digests, so a tag that moves later does not change a running pod |

Policies use Kyverno's CEL policy types (`policies.kyverno.io/v1`). Kyverno 1.20 no longer runs the legacy `ClusterPolicy` (`kyverno.io/v1`), and it blocks creating them. Pod controllers (Deployment, Job and others) are checked through Kyverno's auto-generated rules, so a bad Deployment fails at `kubectl apply`, not later when its pods are created.

## Files
```
kyverno/
├── values.yaml        Helm values for the kyverno chart 3.10.0 (Kyverno 1.20.0)
├── policies/          The three policies above
└── tests/             Kyverno CLI test: sample pods and expected results
```

## Install
Argo CD installs the chart and the policies when the platform app-of-apps lands (#53-#57). By hand:
```bash
helm repo add kyverno https://kyverno.github.io/kyverno/
helm install kyverno kyverno/kyverno --version 3.10.0 -n kyverno --create-namespace -f values.yaml
kubectl apply -f policies/
```

## Connections
- **Image signing (#148):** `verify-edurima-images` trusts only the identity `https://github.com/abdelrahman-a-ibrahim/edurima-platform/.github/workflows/images.yml@refs/heads/main`, issued by `https://token.actions.githubusercontent.com`. A renamed workflow or repo must update the policy.
- **App chart (`charts/app`):** CI applies both resource policies to every rendered release. Our own chart must always pass them.
- **Namespaces:** policies select namespaces by the `kubernetes.io/metadata.name` label, so the environment namespaces must be named `staging` and `prod` (#55).
- **Security baseline:** aligns with `docs/architecture/security.md` (least privilege, defence in depth) and the chart's Pod Security Standards "restricted" settings.

## Data
None. Kyverno keeps policy reports as Kubernetes resources only (reports controller).

## Config
| Item | Where | Notes |
|---|---|---|
| Replicas and resources | `values.yaml` | One admission replica fits the small cluster. Raise it to 3 for high availability when nodes are added |
| `failurePolicy` | each policy | Resource policies fail closed. The image policy uses `Ignore` with a 30 s timeout, so a Rekor or GHCR outage cannot block deploys while it only audits |
| `ghcr` pull secret | namespace `kyverno` | GHCR images are private. Kyverno reads signatures with the Sealed Secret `ghcr` (#54) |

## Switching image verification to Deny
1. The owner turns on signing: `gh variable set IMAGE_SIGNING --body true`. This writes a public Rekor entry that names the repo, which is why it is opt-in (#148).
2. Wait until every running image is signed: `kubectl get policyreports -A` shows no failures for `verify-edurima-images`.
3. In `policies/verify-edurima-images.yaml`, set `validationActions: [Deny]` and `failurePolicy: Fail`.

## How to test
```bash
# Unit tests (13 cases: pass, fail and skip)
docker run --rm -v "$PWD:/k" ghcr.io/kyverno/kyverno-cli:v1.20.0 test /k/tests
```
CI (`.github/workflows/infra.yml`, job `policies`) runs these tests. It also renders the app chart for each environment and applies both resource policies to it. Image verification needs the registry and Rekor, so it is checked on the cluster, not in CI.
