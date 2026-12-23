# `infra/k8s/platform/argocd`

## Purpose
Argo CD is the only way changes reach the cluster (#56, part of #4). It reads this repository and keeps the cluster equal to it: a merged pull request is a deployment, and a `git revert` is a rollback. Nobody runs `kubectl apply` in normal work. Argo CD also manages its own installation from this folder.

## Features
- **Argo CD v3.6.7** (chart `argo/argo-cd` 10.20.13) in the `argocd` namespace under Pod Security `restricted`. The images are pinned by digest and are multi-arch. The CRDs are kept if the release is removed.
- **Self-managed:** `infra/argocd/apps/argocd.yaml` points at the same chart and at `values.yaml` in git. To change Argo CD, change `values.yaml` and merge.
- **UI and API at `https://argocd.edurima.com`:**
  - Traefik serves it, with a certificate from cert-manager (#53).
  - Cloudflare Access in front of the host lets only allowed emails reach the login page.
  - TLS ends at the Ingress, so the server runs with `server.insecure`.
- **Admin login only, for now:** the admin password hash and the server signing key live in the sealed Secret `argocd-secret` (`argocd-secret.sealed.yaml`), never in values or chat.
  - No anonymous users, no web terminal, and no rights for any other user (`policy.default` is empty).
  - When SSO is added, set `admin.enabled: false`.
- **Repository access:** a dedicated SSH deploy key that can only read this repository. It is sealed as `repo-edurima-platform` (`repo-edurima-platform.sealed.yaml`).
- **Network:** one NetworkPolicy per component from the chart. Only the server accepts traffic from outside its namespace; Redis, the repo server and the controller accept only their Argo CD peers. The metrics ports accept only the `monitoring` namespace.
- **Metrics** (#300): the application controller's metrics Service (port 8082) exposes `argocd_app_info`. The ServiceMonitor, the `ArgoAppDegraded` and `ArgoAppOutOfSync` alerts and the dashboard are in `../monitoring/`.
- **Lean:** Dex (SSO), ApplicationSets and notifications are off until needed. Alerts go through Alertmanager (#116, #119).
- **Polling:** git is checked every 3 minutes with jitter, so no inbound GitHub webhook is needed.

## Bootstrap (once per cluster, owner)
Prerequisite: the sealed-secrets controller is running (#54) and `sealed-secrets/pub-cert.pem` is fetched.

1. Create the admin password secret. The script asks for the password at a hidden prompt.
   ```bash
   infra/k8s/platform/argocd/seal-secrets.sh admin
   ```
2. Create the repository key. The script prints a public key.
   ```bash
   infra/k8s/platform/argocd/seal-secrets.sh repo
   ```
3. On GitHub, open **Settings → Deploy keys → Add deploy key**, paste the public key, and leave **Allow write access** off.
4. Commit the two `*.sealed.yaml` files and merge them.
5. Install Argo CD and apply the sealed Secrets.
   ```bash
   # Priority classes first: they only apply to pods created after them (#298).
   kubectl apply -f infra/k8s/platform/namespaces/priority-classes.yaml
   kubectl apply -f infra/k8s/platform/argocd/namespace.yaml
   kubectl apply -f infra/k8s/platform/argocd/argocd-secret.sealed.yaml
   kubectl apply -f infra/k8s/platform/argocd/repo-edurima-platform.sealed.yaml
   helm repo add argo https://argoproj.github.io/argo-helm
   helm install argocd argo/argo-cd --version 10.20.13 \
     -n argocd -f infra/k8s/platform/argocd/values.yaml
   ```
6. Hand Argo CD to itself. From here on, git drives it.
   ```bash
   kubectl apply -f infra/argocd/apps/argocd.yaml
   ```
7. In Cloudflare Zero Trust, add an **Access → Application** (self-hosted) for `argocd.edurima.com`, with a policy that allows only the owner's email.

## Operations
| Task | How |
| --- | --- |
| Change Argo CD settings or upgrade | Edit `values.yaml` (and the chart version in `infra/argocd/apps/argocd.yaml` and the test), merge |
| See what is out of sync | UI, or `kubectl -n argocd get applications` |
| Change the admin password | Run `seal-secrets.sh admin` again, commit, merge |
| Rotate the repository key | Run `seal-secrets.sh repo`, add the new deploy key, merge, then delete the old deploy key |
| Argo CD is broken and can't fix itself | `helm upgrade argocd argo/argo-cd --version 10.20.13 -n argocd -f values.yaml` from a laptop, then let it resync |

## Tests
`tests/argocd-test.sh` runs on a throwaway k3s (CI job `argocd` in `.github/workflows/infra.yml`):

1. Argo CD installs from `values.yaml` under Pod Security `restricted`, with `argocd-secret` supplied from outside the chart, as in production.
2. Admin login works with the bcrypt hash in that Secret, and a wrong password is refused.
3. The Ingress is for `argocd.edurima.com`, with TLS from the `letsencrypt` issuer.
4. An Application for the same chart and values syncs, and every workload stays Healthy, so Argo CD can manage itself. Login still works afterwards.
5. `infra/argocd/apps/argocd.yaml` is accepted by the API server.
