# `infra/k8s/platform/cloudnative-pg`

## Purpose
Postgres is the system of record (#63, part of #6). The CloudNativePG operator runs it from a `Cluster` resource kept in git. It creates the pods, volumes, TLS certificates, Services and the app's credentials, and it handles restarts and failover. One cluster runs in each environment namespace: `edurima-staging` and `edurima-prod`.

## Features
- **Operator 1.31.0** (chart 0.30.0), installed once in `cnpg-system` and watching the whole cluster. The image is pinned by digest and is multi-arch.
- **Postgres 16.16** (`ghcr.io/cloudnative-pg/postgresql:16.16-minimal-trixie`), the same major version as `docker-compose.yml`. It is pinned by digest and is multi-arch.
- **Sizing** stays inside the namespace quotas (#55):

  | | staging | prod |
  | --- | --- | --- |
  | Instances | 1 | 2 (primary + streaming replica) |
  | CPU request | 100m | 250m |
  | Memory request / limit | 256Mi / 512Mi | 512Mi / 1Gi |
  | `shared_buffers` | 64MB | 128MB |
  | Volume | 5Gi | 10Gi each |

- **TLS:** the operator makes its own CA and server certificate and renews them. The minimum version is TLS 1.3. A `pg_hba` rule refuses every unencrypted connection.
- **Credentials:** the operator creates the `edurima` user and database with a random password. It stores them only in the Secret `edurima-<env>-app`. No database password is in git or typed by a person. There is no network login for the superuser.
- **Network:** `network-policy.yaml` builds on the namespace default-deny (#55):
  - Postgres accepts port 5432 only from the `api`, `worker` and `api-migrate` pods of its own namespace.
  - It also accepts traffic from its own instances (replication) and from the operator.
  - It also accepts 5432 from the PgBouncer pods of its own namespace.
  - PgBouncer accepts 5432 only from the `api` and `worker` pods of its own namespace.
  - Prometheus (`monitoring` namespace) may reach the metrics port 9187 only (#300); the PodMonitor and alerts are in `../monitoring/`.
  - Web pods and every other namespace are refused.
  - The Postgres and PgBouncer pods may call the Kubernetes API on 6443/443; their instance managers need it.
- **PgBouncer (#136):** a CloudNativePG `Pooler` per environment (`edurima-<env>-pooler-rw`) in transaction mode. The API and worker connect to it; it shares a few Postgres connections among every pod's small SQLAlchemy pool, so 20 API pods fit in `max_connections` (100).

  | | staging | prod |
  | --- | --- | --- |
  | PgBouncer pods | 1 | 2 |
  | Postgres connections (`default_pool_size`) | 10 | 20 |
  | Client connections (`max_client_conn`) | 500 | 500 |

  `max_prepared_statements` is 200 because asyncpg uses named prepared statements; PgBouncer 1.21+ re-prepares them on whichever server connection runs the transaction. The app holds nothing across transactions (its advisory locks are transaction-level). Migrations bypass PgBouncer through `MIGRATION_DATABASE_URL`.
- **Pod security:** all pods meet Pod Security "restricted", including `cnpg-system`.

## Files
```
cloudnative-pg/
├── namespace.yaml         cnpg-system, Pod Security "restricted"
├── operator-values.yaml   Helm values: pinned image, resources, security context
├── cluster-staging.yaml   Cluster edurima-staging
├── cluster-prod.yaml      Cluster edurima-prod
├── pooler-staging.yaml    PgBouncer edurima-staging-pooler-rw (#136)
├── pooler-prod.yaml       PgBouncer edurima-prod-pooler-rw (#136)
├── network-policy.yaml    Who may reach Postgres and PgBouncer; both to the Kubernetes API
└── tests/cluster-test.sh  Proof on a throwaway k3s (runs in CI)
```

## Install
Argo CD will apply this when the app-of-apps lands (#57). The namespaces and their policies (#55) must exist first. To install by hand:
```bash
kubectl apply -f namespace.yaml
helm repo add cnpg https://cloudnative-pg.github.io/charts
helm install cnpg cnpg/cloudnative-pg --version 0.30.0 -n cnpg-system -f operator-values.yaml
for env in staging prod; do
  kubectl apply -n "$env" -f network-policy.yaml
  kubectl apply -f "cluster-$env.yaml"
  kubectl apply -f "pooler-$env.yaml"
done
kubectl -n prod get cluster edurima-prod   # STATUS "Cluster in healthy state"
```

## Connecting the API
The API and worker read `DATABASE_URL` (through PgBouncer) and the migration job reads `MIGRATION_DATABASE_URL` (direct) from their sealed Secret `edurima-api` (see `infra/k8s/values/<env>/api.yaml`). Build it from the operator's Secret once per environment. Then seal it with `seal.sh` (#54).

1. Read the generated URI into a git-ignored file:
   ```bash
   kubectl -n prod get secret edurima-prod-app -o jsonpath='{.data.uri}' | base64 -d
   ```
2. In `.secrets/api-prod.env`, set both URLs from that URI with these changes:
   - the scheme becomes `postgresql+asyncpg://`;
   - `?ssl=require` is added at the end;
   - `DATABASE_URL` uses the PgBouncer host `edurima-prod-pooler-rw`; `MIGRATION_DATABASE_URL` keeps the primary's host `edurima-prod-rw`.
   ```
   DATABASE_URL=postgresql+asyncpg://edurima:<password>@edurima-prod-pooler-rw.prod:5432/edurima?ssl=require
   MIGRATION_DATABASE_URL=postgresql+asyncpg://edurima:<password>@edurima-prod-rw.prod:5432/edurima?ssl=require
   ```
3. Add the other API secrets to the same file and seal it (`make seal NS=prod NAME=edurima-api ENV=.secrets/api-prod.env OUT=...`).

Read-only queries can use `DATABASE_READ_URL` with the `edurima-prod-ro` host (direct; add a `type: ro` Pooler first if replicas get many clients).

## Operations
| Task | How |
| --- | --- |
| Minor upgrade (16.x) | New image digest in `imageName`. The operator restarts replicas first, then switches the primary over. |
| More memory or CPU | Edit `resources` and `shared_buffers`. Stay inside the namespace quota (#55). |
| Bigger volume | Raise `storage.size`. The StorageClass must allow expansion (local-path does not: plan a new cluster and restore). |
| Status | `kubectl -n prod get cluster`, or the `cnpg` kubectl plugin: `kubectl cnpg status edurima-prod -n prod`. |
| More app connections | Raise `default_pool_size` in `pooler-<env>.yaml`; keep the total of all pools under `max_connections` minus about 10 for the operator, migrations and psql. |
| PgBouncer stats | `kubectl -n prod logs deploy/edurima-prod-pooler-rw`; metrics on port 9127. |
| Operator upgrade | New chart version and image digest in `operator-values.yaml`. Read the release notes first. |

## Known limits
- **Backups are not set up here.** Base backups and WAL archiving to R2 come with #64; restore drills come with #6. Until then a lost volume loses data.
- **Single node:** both prod instances share one VM. The replica protects against a crashed pod and allows rolling upgrades, not a lost node. A second node comes in the "Growth" phase (`docs/architecture/scalability.md`).
- **The API checks encryption, not the server certificate** (`ssl=require`). The NetworkPolicy limits who can sit on the path. Verifying against `edurima-<env>-ca` is a later hardening step.

## Test
`tests/cluster-test.sh` runs in the `cloudnative-pg` job of `.github/workflows/infra.yml`. It needs Docker and checks these things:
1. The operator installs from these values.
2. `edurima-staging` becomes ready under the quota and default-deny.
3. An `api` pod connects over TLS 1.3, and an unencrypted connection is refused.
4. A `web` pod and an `api` pod in prod are blocked by the network (refused or timed out, never a Postgres answer).
5. `cluster-prod.yaml` and `pooler-prod.yaml` pass the operator's webhook (dry run).
6. PgBouncer starts; the `api` pod connects through it.
7. `pgbench -M prepared` with 20 clients runs 1000 transactions through PgBouncer with no errors, and Postgres holds at most 10 app connections.
8. A `web` pod cannot reach PgBouncer.
