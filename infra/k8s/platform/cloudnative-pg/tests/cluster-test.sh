#!/usr/bin/env bash
# cluster-test.sh: prove the Postgres setup (#63) on a real k3s.
#   1. The operator installs from our values in a "restricted" namespace.
#   2. edurima-staging becomes ready inside the staging quota and the
#      namespace default-deny (#55), with the operator-made app Secret.
#   3. An "api" pod in staging connects over TLS 1.3 with that Secret.
#      Its role obeys row-level security (#37).
#   4. A connection without TLS is refused.
#   5. A "web" pod in staging cannot reach Postgres (network refusal).
#   6. An "api" pod in prod cannot reach the staging Postgres.
#   7. PgBouncer (#136) starts; the api pod connects through it over TLS.
#   8. 20 clients with named prepared statements (as asyncpg uses them) run
#      through PgBouncer in transaction mode on its 10 Postgres connections.
#   9. A "web" pod cannot reach PgBouncer.
# It also dry-runs cluster-prod.yaml and pooler-prod.yaml against the
# operator's webhook.
# Usage (needs Docker):  infra/k8s/platform/cloudnative-pg/tests/cluster-test.sh
set -euo pipefail

DIR="$(cd "$(dirname "$0")/.." && pwd)"
NS_DIR="$DIR/../namespaces"
HELM_IMAGE="${HELM_IMAGE:-alpine/helm:3.19.0@sha256:aef9b56f64e866207d9591d0abd8f6d767b36aadd12edf68f8a719716d9d29c9}"
CHART_URL="https://github.com/cloudnative-pg/charts/releases/download/cloudnative-pg-v0.30.0/cloudnative-pg-0.30.0.tgz"
CHART_SHA256="993da831f6ef8dd38b8d22da88a4c21fc4d5a520c02a1ceee4cde4f593e77c3c"
# The client pods use the cluster's own Postgres image, already on the node.
PG_IMAGE=$(sed -n 's/^  imageName: //p' "$DIR/cluster-staging.yaml")
# shellcheck source=../../../tests/lib-k3s.sh
source "$DIR/../../tests/lib-k3s.sh"

WORK=$(mktemp -d)
start_k3s
trap 'rm -rf "$WORK"; docker rm -f "$K3S_NAME" >/dev/null 2>&1 || true' EXIT

# ---------------------------------------------------------------------------
# Namespace baseline exactly as production: Pod Security, quotas, default-deny.
# ---------------------------------------------------------------------------
k apply -f - < "$NS_DIR/namespaces.yaml" >/dev/null
k apply -f - < "$NS_DIR/quota-staging.yaml" >/dev/null
k apply -f - < "$NS_DIR/quota-prod.yaml" >/dev/null
for env in staging prod; do k apply -n "$env" -f - < "$NS_DIR/network-policies.yaml" >/dev/null; done

# ---------------------------------------------------------------------------
# 1. Operator from the pinned chart. The CRDs are too large for the
# last-applied annotation, so apply server-side.
# ---------------------------------------------------------------------------
curl -sSLo "$WORK/chart.tgz" "$CHART_URL"
echo "$CHART_SHA256  $WORK/chart.tgz" | sha256sum -c - >/dev/null || fail "chart checksum mismatch"
k apply -f - < "$DIR/namespace.yaml" >/dev/null
docker run --rm -v "$WORK:/w" -v "$DIR:/v" "$HELM_IMAGE" \
  template cnpg /w/chart.tgz -n cnpg-system -f /v/operator-values.yaml --include-crds > "$WORK/operator.yaml"
k apply --server-side -n cnpg-system -f - < "$WORK/operator.yaml" >/dev/null
k -n cnpg-system rollout status deploy/cnpg-cloudnative-pg --timeout=180s >/dev/null
pass "operator running"

# ---------------------------------------------------------------------------
# 2. Staging cluster. The webhook may need a few seconds after the rollout
# before it accepts objects, so retry the apply.
# ---------------------------------------------------------------------------
k apply -n staging -f - < "$DIR/network-policy.yaml" >/dev/null
for i in $(seq 1 30); do
  k apply -f - < "$DIR/cluster-staging.yaml" >/dev/null 2>&1 && break
  [[ $i == 30 ]] && fail "cluster not accepted: $(k apply -f - < "$DIR/cluster-staging.yaml" 2>&1)"
  sleep 3
done
for _ in $(seq 1 60); do k -n staging get cluster edurima-staging -o name >/dev/null 2>&1 && break; sleep 2; done
if ! k -n staging wait cluster/edurima-staging --for=condition=Ready --timeout=600s >/dev/null; then
  k -n staging get cluster,pods,jobs,events 2>&1 | tail -40
  fail "edurima-staging not ready"
fi
k -n staging get secret edurima-staging-app >/dev/null || fail "app Secret missing"
pass "edurima-staging ready, app Secret created"

# "Ready" can come before the primary is behind the -rw Service, so wait for
# the Service endpoint too.
for _ in $(seq 1 60); do
  [[ -n $(k -n staging get endpoints edurima-staging-rw -o jsonpath='{.subsets[0].addresses[0].ip}' 2>/dev/null) ]] && break; sleep 2
done

# The prod definition is not started here (two instances), but the API
# server and the operator's webhook must accept it as written.
k apply --dry-run=server -f - < "$DIR/cluster-prod.yaml" >/dev/null || fail "cluster-prod.yaml rejected"
pass "cluster-prod.yaml accepted by the operator webhook"

# A pod that meets Pod Security "restricted" and the quota, runs one shell
# command with the database password in PGPASSWORD, and prints its output.
#   $1 name  $2 namespace  $3 app label  $4 password Secret  $5 command
run_pod() {
k apply -f - >/dev/null <<YAML
apiVersion: v1
kind: Pod
metadata: {name: $1, namespace: $2, labels: {app.kubernetes.io/name: $3}}
spec:
  restartPolicy: Never
  automountServiceAccountToken: false
  securityContext: {runAsNonRoot: true, runAsUser: 26, runAsGroup: 26, seccompProfile: {type: RuntimeDefault}}
  containers:
    - name: psql
      image: $PG_IMAGE
      command: ["sh", "-c", $(printf '%s' "$5" | python3 -c 'import json,sys; print(json.dumps(sys.stdin.read()))')]
      env:
        - name: PGPASSWORD
          valueFrom: {secretKeyRef: {name: $4, key: password}}
        - {name: HOME, value: /tmp}
      securityContext: {allowPrivilegeEscalation: false, readOnlyRootFilesystem: true, capabilities: {drop: ["ALL"]}}
      resources: {requests: {cpu: 10m, memory: 32Mi}, limits: {memory: 64Mi}}
      volumeMounts: [{name: tmp, mountPath: /tmp}]
  volumes: [{name: tmp, emptyDir: {sizeLimit: 16Mi}}]
YAML
  for _ in $(seq 1 120); do
    PHASE=$(k -n "$2" get pod "$1" -o jsonpath='{.status.phase}')
    [[ $PHASE == Succeeded || $PHASE == Failed ]] && break; sleep 2
  done
  k -n "$2" logs "$1" 2>&1 || true
}

# A client pod that prints the TLS version of its own connection, or psql's
# last error. The k3s policy controller adds a new pod's IP to its rules a few
# seconds after start and REJECTs until then ("Connection refused"), so psql
# retries a network error for about 30 seconds before giving up.
#   $1 name  $2 namespace  $3 app label  $4 password Secret  $5 sslmode
#   $6 host (default: the primary's Service)
client() {
  local host=${6:-edurima-staging-rw.staging.svc}
  run_pod "$1" "$2" "$3" "$4" "for i in 1 2 3 4 5 6 7 8 9 10; do out=\$(psql 'host=$host dbname=edurima user=edurima sslmode=$5 connect_timeout=5' -tAc 'select version from pg_stat_ssl where pid = pg_backend_pid()' 2>&1); case \$out in *refused*|*timeout*) sleep 2;; *) break;; esac; done; echo \$out"
}

# ---------------------------------------------------------------------------
# 3. The API's pod connects, encrypted.
# ---------------------------------------------------------------------------
OUT=$(client api staging api edurima-staging-app require)
if [[ "$OUT" != *TLSv1.3* ]]; then
  k -n staging get endpoints,pods --show-labels 2>&1 | tail -20
  fail "api pod: $OUT"
fi
pass "api pod connects over TLSv1.3"

# Row-level security (#37) needs an ordinary role, and citext marked leakproof.
OUT=$(run_pod rls staging api edurima-staging-app "for i in \$(seq 1 15); do out=\$(psql 'host=edurima-staging-rw.staging.svc dbname=edurima user=edurima sslmode=require connect_timeout=5' -tAc \"select rolsuper or rolbypassrls, (select bool_and(proleakproof) from pg_proc where proname in ('citext_eq', 'citext_cmp')) from pg_roles where rolname = current_user\" 2>&1) && break; sleep 2; done; echo \$out")
[[ "$OUT" == "f|t" ]] && pass "app role obeys row-level security; citext is leakproof" || fail "row-level security setup: $OUT"

# ---------------------------------------------------------------------------
# 4. Same pod, TLS off: pg_hba must refuse it.
# ---------------------------------------------------------------------------
OUT=$(client api-nossl staging api edurima-staging-app disable)
[[ "$OUT" == *"no encryption"* || "$OUT" == *"rejects connection"* ]] && pass "unencrypted connection refused" || fail "no-TLS: $OUT"

# ---------------------------------------------------------------------------
# 5. Web pod in the same namespace: blocked by the network. The policy
# controller rejects or drops the packets; any answer from Postgres itself
# (a result or a password error) would mean the network let it through.
# ---------------------------------------------------------------------------
OUT=$(client web staging web edurima-staging-app require)
blocked() { [[ "$1" == *refused* || "$1" == *"timeout expired"* ]]; }
blocked "$OUT" && pass "web pod cannot reach Postgres" || fail "web pod: $OUT"

# ---------------------------------------------------------------------------
# 6. An api pod in prod, holding the right password: still blocked.
# ---------------------------------------------------------------------------
PW=$(k -n staging get secret edurima-staging-app -o jsonpath='{.data.password}' | base64 -d)
k -n prod create secret generic staging-pw --from-literal=password="$PW" >/dev/null
OUT=$(client api prod api staging-pw require)
blocked "$OUT" && pass "prod pod cannot reach staging Postgres" || fail "prod pod: $OUT"

# ---------------------------------------------------------------------------
# 7. PgBouncer (#136). The pooler's Deployment is named after the Pooler.
# ---------------------------------------------------------------------------
k apply -f - < "$DIR/pooler-staging.yaml" >/dev/null || fail "pooler-staging.yaml rejected"
for _ in $(seq 1 60); do k -n staging get deploy edurima-staging-pooler-rw -o name >/dev/null 2>&1 && break; sleep 2; done
if ! k -n staging rollout status deploy/edurima-staging-pooler-rw --timeout=240s >/dev/null; then
  k -n staging get pooler,pods,events 2>&1 | tail -30
  # Why each init container last stopped, and its last output.
  k -n staging get pods -l cnpg.io/poolerName=edurima-staging-pooler-rw \
    -o jsonpath='{range .items[*].status.initContainerStatuses[*]}{.name}: {.lastState.terminated.reason} exit={.lastState.terminated.exitCode}{"\n"}{end}'
  k -n staging logs -l cnpg.io/poolerName=edurima-staging-pooler-rw -c bootstrap-controller --previous --tail=20 2>&1 || true
  fail "pooler not ready"
fi
k apply --dry-run=server -f - < "$DIR/pooler-prod.yaml" >/dev/null || fail "pooler-prod.yaml rejected"
pass "PgBouncer running; pooler-prod.yaml accepted"
for _ in $(seq 1 60); do
  [[ -n $(k -n staging get endpoints edurima-staging-pooler-rw -o jsonpath='{.subsets[0].addresses[0].ip}' 2>/dev/null) ]] && break; sleep 2
done

POOLER=edurima-staging-pooler-rw.staging.svc
OUT=$(client api-pool staging api edurima-staging-app require "$POOLER")
if [[ "$OUT" != *TLSv1.3* ]]; then
  k -n staging get pods --show-labels 2>&1 | tail -20
  k -n staging logs deploy/edurima-staging-pooler-rw --tail=30 2>&1 || true
  fail "api pod through PgBouncer: $OUT"
fi
pass "api pod connects through PgBouncer (Postgres side over TLSv1.3)"

# ---------------------------------------------------------------------------
# 8. Load through the pooler: pgbench with 20 clients and -M prepared (named
# prepared statements, like asyncpg). Transaction mode must re-prepare them
# on whichever server connection runs each transaction, with no errors.
# One pgbench thread per client (-j 20): pgbench 16 prepares statements with
# blocking calls, so with fewer threads one client waiting for a server
# connection stalls the others on its thread while they hold one (a pgbench
# artefact; asyncpg never blocks like that).
# ---------------------------------------------------------------------------
# connect_timeout: until the policy controller knows the new pod, packets
# may be dropped instead of refused, and a connect would hang for minutes.
# So the pod first waits until psql gets through, then runs pgbench.
CONN="host=$POOLER dbname=edurima user=edurima sslmode=require connect_timeout=5"
OUT=$(run_pod bench staging api edurima-staging-app "for i in \$(seq 1 20); do psql '$CONN' -tAc 'select 1' >/dev/null 2>&1 && break; sleep 2; done; pgbench -i -s 1 -q '$CONN' 2>&1 | tail -2; timeout 120 pgbench -n -M prepared -c 20 -j 20 -t 50 '$CONN' 2>&1 | tail -12")
if [[ "$OUT" != *"processed: 1000/1000"* ]] || [[ "$OUT" == *"failed transactions: "[1-9]* ]]; then
  echo "$OUT"
  k -n staging get pod bench -o wide 2>&1 || true
  k -n staging logs deploy/edurima-staging-pooler-rw --tail=30 2>&1 || true
  fail "pgbench through PgBouncer failed"
fi
pass "20 clients with prepared statements through PgBouncer (transaction mode)"

# Postgres saw at most default_pool_size (10) app connections, not 20.
OUT=$(run_pod conns staging api edurima-staging-app "for i in \$(seq 1 15); do out=\$(psql 'host=edurima-staging-rw.staging.svc dbname=edurima user=edurima sslmode=require connect_timeout=5' -tAc \"select count(*) from pg_stat_activity where usename = 'edurima' and application_name <> 'psql'\" 2>&1) && break; sleep 2; done; echo \$out")
[[ "$OUT" =~ ^[0-9]+$ && "$OUT" -le 10 ]] && pass "Postgres holds $OUT app connections (pool size 10)" || fail "connection count: $OUT"

# ---------------------------------------------------------------------------
# 9. The web pod is refused by PgBouncer's network rule too.
# ---------------------------------------------------------------------------
OUT=$(client web-pool staging web edurima-staging-app require "$POOLER")
blocked "$OUT" && pass "web pod cannot reach PgBouncer" || fail "web pod via PgBouncer: $OUT"
echo "All CloudNativePG checks passed."
