# `infra/k8s/platform/cert-manager`

## Purpose
Every public host (`edurima.com`, `api.edurima.com`, the staging hosts, later Jitsi) needs a trusted TLS certificate that renews by itself (#53). cert-manager gets them from Let's Encrypt. It watches each Ingress that carries the `cert-manager.io/cluster-issuer` annotation, asks Let's Encrypt for a certificate, proves domain ownership with DNS-01 through Cloudflare, and stores the result in the Secret the Ingress names. It renews each certificate 30 days before it expires.

## Features
- **cert-manager v1.22.0** (chart `jetstack/cert-manager` v1.22.0), in its own `cert-manager` namespace under Pod Security `restricted`. Every image is pinned by digest and is multi-arch. The CRDs are installed by the chart and are kept if the release is uninstalled.
- **Two ClusterIssuers** (`cluster-issuers.yaml`):

  | Name | Directory | Use |
  | --- | --- | --- |
  | `letsencrypt` | production | Real, trusted certificates. The app chart's values use it. |
  | `letsencrypt-staging` | staging | Same flow, untrusted certificates, much higher rate limits. Try a new host here first. |

- **DNS-01 via Cloudflare:** Let's Encrypt checks a TXT record that cert-manager writes through the Cloudflare API. Port 80 never needs to be open for ACME, and wildcard names work. The solver only answers for names in `edurima.com`; any other name fails at once.
- **Least privilege:**
  - The Cloudflare token can edit DNS for the `edurima.com` zone only.
  - The token lives only in a sealed Secret.
  - Leader-election leases stay in the `cert-manager` namespace, so cert-manager has no rights in `kube-system`.
  - Deleting a Certificate also deletes its Secret, so no stale private keys stay behind.
- **No contact email** on the ACME accounts. Let's Encrypt stopped sending expiry emails in 2025, so an email adds nothing, and this keeps personal data out of a third party.
- **Metrics:** exposed with `prometheus.io` annotations. A ServiceMonitor and an expiry alert are a follow-up to kube-prometheus-stack (#116); see `../monitoring/README.md`.

## Install
In this order, once per cluster (Argo CD takes this over with #56/#57):

1. Create the namespace.
   ```bash
   kubectl apply -f infra/k8s/platform/cert-manager/namespace.yaml
   ```
2. Install the chart with our values.
   ```bash
   helm repo add jetstack https://charts.jetstack.io
   helm install cert-manager jetstack/cert-manager --version v1.22.0 \
     -n cert-manager -f infra/k8s/platform/cert-manager/values.yaml
   ```
3. Create and seal the Cloudflare token (next section).
4. Apply the issuers.
   ```bash
   kubectl apply -f infra/k8s/platform/cert-manager/cluster-issuers.yaml
   ```

## Cloudflare API token (owner action)
The token is a secret: never paste it in chat, an issue or a commit.

1. In Cloudflare, open **My Profile → API Tokens → Create Token** and pick the template **Edit zone DNS**.
2. Permissions: `Zone / DNS / Edit` and `Zone / Zone / Read`.
3. Zone Resources: `Include / Specific zone / edurima.com`. Do not pick "All zones".
4. Optional: add the cluster's public IP under **Client IP Address Filtering**.
5. Create the token and copy it.
6. Open `.secrets/cloudflare.env` (git-ignored) in an editor and write one line, `api-token=<the token>`. An editor keeps the token out of shell history.
7. Seal it:
   ```bash
   make seal NS=cert-manager NAME=cloudflare-api-token ENV=.secrets/cloudflare.env \
     OUT=infra/k8s/platform/cert-manager/cloudflare-api-token.sealed.yaml
   ```
8. Commit only the `.sealed.yaml` file, apply it with `kubectl apply -f`, then delete `.secrets/cloudflare.env`.

## Using it
Add one annotation to an Ingress that has a `tls` block; the app chart does this from `ingress.annotations`:
```yaml
annotations:
  cert-manager.io/cluster-issuer: letsencrypt
```
cert-manager creates a `Certificate` named after the Ingress's TLS Secret (for the API: `api-tls`).

## Operations
| Task | Command |
| --- | --- |
| Certificates and their state | `kubectl get certificates -A` |
| Why a certificate is stuck | `kubectl describe certificate <name> -n <ns>`, then `kubectl get orders,challenges -n <ns>` |
| Issuer health | `kubectl get clusterissuers` |
| Force a renewal | `cmctl renew <name> -n <ns>` (or delete the Secret) |
| Rotate the Cloudflare token | Create a new token, re-seal it (steps above), apply, then delete the old token in Cloudflare |
| Upgrade | Change the chart version and image digests in `values.yaml` and the test, run the test, then `helm upgrade` |

## Tests
`tests/cert-manager-test.sh` runs on a throwaway k3s (CI job `cert-manager` in `.github/workflows/infra.yml`):

1. cert-manager installs from `values.yaml` under Pod Security `restricted`.
2. Both issuers are accepted, and `letsencrypt-staging` registers a real ACME account. The prod issuer is only dry-run.
3. The prod api Ingress, rendered from the app chart, gets a Ready Certificate and a TLS Secret for `api.edurima.com`. A local CA issuer stands in for Let's Encrypt.
4. A name in `edurima.com` gets a DNS-01 Challenge that uses the Cloudflare token. The test token is fake, so nothing is written to DNS.
5. A name outside `edurima.com` finds no solver; its order ends `errored` with no Challenge.
