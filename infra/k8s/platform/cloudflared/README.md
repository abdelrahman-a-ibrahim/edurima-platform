# Cloudflare Tunnel (#142)

## Purpose
Visitors reach the platform through Cloudflare only. `cloudflared` opens connections from the cluster **out** to Cloudflare, so the server needs no open port 80 or 443 and its address stays private.

## Features
- **Routes in git** (`cloudflared.yaml`): www, api, staging, staging-api, argocd and grafana go to Traefik over HTTPS, with the certificate checked. Any other name gets 404.
- **Two pods**, evicted last, with a disruption budget.
- **Locked down:** Pod Security `restricted`, read-only file system, no incoming connections, outgoing only to DNS, Traefik and Cloudflare's port 7844.
- **`meet.edurima.com` is not here.** Lecture video uses UDP straight to the server ([jitsi](../jitsi/README.md)), so that host shows the server's address.

## Status
Prepared, not running: it needs the owner's Cloudflare account and a cluster. Tested so far: the routes with the real `cloudflared`, the manifests against the Kubernetes schema and our policies. **Not** tested: a real connection to Cloudflare.

## Setup (owner, once)
Before: edurima.com uses Cloudflare's DNS (#42), and the platform's certificates exist (cert-manager).

1. On your computer: `brew install cloudflared`, then `cloudflared tunnel login` and choose edurima.com in the browser.
2. Create the tunnel. The command prints its id and the path of a JSON key file:

   ```bash
   cloudflared tunnel create edurima
   ```

3. Put both in a git-ignored file. The key is a secret: never in chat, issues or commits.

   ```bash
   mkdir -p .secrets
   ID=<tunnel id>
   { echo "TUNNEL_ID=$ID"; echo "credentials.json=$(tr -d '\n' < ~/.cloudflared/$ID.json)"; } > .secrets/cloudflared.env
   make seal NS=cloudflared NAME=cloudflared ENV=.secrets/cloudflared.env \
     OUT=infra/k8s/platform/cloudflared/cloudflared.sealed.yaml
   ```

4. Commit the sealed file, merge it, and delete `.secrets/cloudflared.env`.
5. Protect argocd and grafana with **Cloudflare Access** first ([argocd](../argocd/README.md), [monitoring](../monitoring/README.md)). Without it their login pages are public.
6. Start it: `kubectl apply -f infra/argocd/on-demand/cloudflared.yaml`, then wait for two Ready pods in `cloudflared`.
7. Point each name at the tunnel, `staging.edurima.com` first:

   ```bash
   cloudflared tunnel route dns edurima staging.edurima.com
   ```

   A name that already has a DNS record is refused. Delete the old record in Cloudflare, then repeat.
8. Open each site. When all work, close ports 80 and 443 in the cloud firewall. Keep UDP 10000 for Jitsi, and first check how the `meet.edurima.com` page itself is reached: it still needs 443.
9. Move `infra/argocd/on-demand/cloudflared.yaml` to `infra/argocd/apps/`, so Argo CD's root manages it.

## Going back
Point the DNS records at the server's address again and open 443. The tunnel can keep running meanwhile.

## How to test
```bash
infra/k8s/platform/cloudflared/tests/routes-test.sh
```

After go-live: `curl --resolve www.edurima.com:443:<server address> https://www.edurima.com` must fail from outside.
