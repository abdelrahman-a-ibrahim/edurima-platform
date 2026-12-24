#!/usr/bin/env bash
# routes-test.sh: check the tunnel's routes with the pinned cloudflared itself (#142).
# Needs Docker and Python with PyYAML; contacts neither Cloudflare nor a cluster.
set -euo pipefail
cd "$(dirname "$0")/.."

# The config and the image exactly as they are deployed. The folder is inside the
# checkout: Docker on a Mac can't see the system's temporary folder.
tmp=$(mktemp -d "$PWD/.routes-test.XXXXXX"); trap 'rm -rf "$tmp"' EXIT; chmod 755 "$tmp"
image=$(python3 - "$tmp" <<'PY'
import sys, yaml
docs = list(yaml.safe_load_all(open("cloudflared.yaml")))
config = next(d for d in docs if d["kind"] == "ConfigMap")["data"]["config.yaml"]
open(f"{sys.argv[1]}/config.yaml", "w").write(config)
print(next(d for d in docs if d["kind"] == "Deployment")["spec"]["template"]["spec"]["containers"][0]["image"])
PY
)
cf() { docker run --rm --network none -v "$tmp:/c:ro" "$image" tunnel --config /c/config.yaml ingress "$@" 2>&1; }

cf validate

# Every public host in our values must have a route; other names and Jitsi must not.
hosts=$(grep -rhoE '^ +- [a-z-]+\.edurima\.com$' ../../values ../argocd ../monitoring | awk '{print $2}' | sort -u)
for host in $hosts argocd.edurima.com; do
  cf rule "https://$host" | grep -q "traefik" || { echo "FAIL: no route for $host"; exit 1; }
  echo "ok: $host"
done
for host in meet.edurima.com unknown.example; do
  cf rule "https://$host" | grep -q "http_status:404" || { echo "FAIL: $host should be refused"; exit 1; }
  echo "ok: $host is refused"
done
