# `infra/k8s/platform/sealed-secrets`

## Purpose
Lets us keep every Secret in git, encrypted, so the whole cluster can be rebuilt from the repo by Argo CD (#54). A `SealedSecret` is encrypted with the controller's public key. Only the controller inside the cluster, which holds the private key, can turn it back into a normal `Secret`.

## Features
- Sealed Secrets controller 0.41.2 (chart 2.22.0), image pinned by digest, in `kube-system` under the default name, so `kubeseal` needs no flags.
- **Strict scope:** a sealed file only decrypts under the exact name and namespace it was sealed for. A prod secret copied into staging stays sealed.
- **Offline sealing:** with `pub-cert.pem` committed, anyone can seal without cluster access. The certificate is public; it can only encrypt.
- **Automatic key renewal** every 30 days. Old keys are kept, so older sealed files still decrypt.
- Runs non-root, read-only root filesystem, no capabilities, `RuntimeDefault` seccomp, 128Mi memory limit.
- `seal.sh` refuses env files that git would track. `backup-key.sh` refuses to write keys to a tracked path and creates the file with mode 600.

## Files
```
sealed-secrets/
├── values.yaml            Helm values
├── seal.sh                Env file -> SealedSecret (also: make seal)
├── backup-key.sh          Export the private keys for the password manager
├── pub-cert.pem           Public sealing certificate (added after install)
└── tests/cluster-test.sh  Proves the full flow on a throwaway k3s
```

## Install
Argo CD will install it with the platform app-of-apps (#57). By hand, once per cluster:
```bash
helm repo add sealed-secrets https://bitnami.github.io/sealed-secrets
helm install sealed-secrets sealed-secrets/sealed-secrets --version 2.22.0 -n kube-system -f values.yaml
kubeseal --fetch-cert > infra/k8s/platform/sealed-secrets/pub-cert.pem   # commit this file
infra/k8s/platform/sealed-secrets/backup-key.sh                          # then store and delete
```

## Seal a secret
1. Write `KEY=value` lines into a file under `.secrets/` (git-ignored), for example `.secrets/prod-edurima-api.env`. Type the values yourself; never paste them in chat.
2. Seal it:
   ```bash
   make seal NS=prod NAME=edurima-api ENV=.secrets/prod-edurima-api.env OUT=infra/k8s/values/prod/edurima-api.sealed.yaml
   ```
3. Commit the `.sealed.yaml` file and delete the `.env` file.

To change one value, edit the env file with all keys and seal again. The whole Secret is replaced.

## Key backup
The private keys are the only way to read the sealed files. If the cluster is lost without a backup, every secret must be recreated by hand at the provider (database, Paymob, Brevo, R2, MFA key).
- Run `backup-key.sh` after install and again every month, after the renewal. The newest backup holds every key.
- Store the file as an attachment in the password manager entry `Edurima sealed-secrets keys`, then delete it.
- Never commit it, never send it in chat or an issue.

Restore on a new cluster, before installing the controller:
```bash
kubectl apply -f sealed-secrets-keys.yaml
helm install sealed-secrets ...   # the controller picks the restored keys up
```

## Rotation
| Event | What to do |
| --- | --- |
| Monthly renewal (automatic) | Nothing breaks. To move old files onto the new key: `kubeseal --re-encrypt < f.sealed.yaml > tmp && mv tmp f.sealed.yaml`, then commit. Then refresh `pub-cert.pem` and the key backup |
| A secret value leaked | Rotate the value at the provider first, then seal the new value. Re-sealing alone does not help: the old value is still valid |
| The private key leaked | Treat every sealed value as leaked. Rotate all values at their providers, delete the old keys (`kubectl -n kube-system delete secret -l sealedsecrets.bitnami.com/sealed-secrets-key`), restart the controller, refresh `pub-cert.pem`, re-seal everything, take a new backup. See `docs/runbooks/incident-response.md` |

## Connections
- **Used by:** the API secret `edurima-api` (`infra/k8s/values/<env>/api.yaml`), the GHCR pull secret for Kyverno (`../kyverno`), and later the database and R2 credentials.
- **Later:** External Secrets with a cloud secret manager (`docs/architecture/scalability.md`).

## How to test
Needs Docker, `kubectl` and `kubeseal`. Starts k3s, installs the controller from these values, seals offline, checks the value decrypts in `prod` and stays sealed when copied to `staging`:
```bash
infra/k8s/platform/sealed-secrets/tests/cluster-test.sh
```
CI runs it in the `infra` workflow (`sealed-secrets` job).
