# Runbooks

Step-by-step plans for operating Edurima when something needs a human. Follow them instead of improvising, and fix the runbook when reality differs.

| Runbook | Use it when |
| --- | --- |
| [`incident-response.md`](incident-response.md) | Anything goes wrong: outage, security incident, data breach, leaked secret (#155). Severity levels, containment, secret rotation, restore, notifying users and the regulator, post-mortem template |
| [`leaked-recording.md`](leaked-recording.md) | A recorded lesson shows up somewhere it should not be: tracing the copy to an account by its invisible watermark, and switching the watermark on (#165) |
| [`oracle-cloud-setup.md`](oracle-cloud-setup.md) | Opening the Oracle Cloud account once: free limits, home region, MFA, A1 capacity test, optional Pay As You Go upgrade, Terraform access, Hetzner plan B (#2, #50) |
| [`live-session.md`](live-session.md) | Every live lecture: preparing, joining as moderator, starting, recording, ending, uploading the recording, and what to do when Jitsi fails (#133) |
| [`production-cutover.md`](production-cutover.md) | Going live on 15 January: decisions, settings, automatic and manual checks, go or no-go, the first two days (#126) |

Sealed Secrets (sealing, key backup, rotation): [`infra/k8s/platform/sealed-secrets/README.md`](../../infra/k8s/platform/sealed-secrets/README.md).

Argo CD (bootstrap, admin password, repository key): [`infra/k8s/platform/argocd/README.md`](../../infra/k8s/platform/argocd/README.md).

App-of-apps (sync waves, projects, adding a component): [`infra/argocd/README.md`](../../infra/argocd/README.md).

Deploys, prod promotion and rollback: [`deploy-and-rollback.md`](deploy-and-rollback.md).

TLS certificates (Cloudflare token, stuck certificates, renewal): [`infra/k8s/platform/cert-manager/README.md`](../../infra/k8s/platform/cert-manager/README.md).

Postgres clusters (connection string, sizing, upgrades): [`infra/k8s/platform/cloudnative-pg/README.md`](../../infra/k8s/platform/cloudnative-pg/README.md).

Planned: database restore (#6).
