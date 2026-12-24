# Oracle Cloud account setup

One-time steps to open the Oracle Cloud account that hosts the k3s server (see the README, section "Runtime"). The account owner does these steps in the browser. Terraform (#2) and the server bootstrap (#50) take over afterwards.

> **Never paste keys, passwords or private OCIDs into chat, issues or commits.** Keys stay on your machine (`~/.oci/`) or go into GitHub with `gh secret set`.

## What the free tier gives us

Source: [Oracle "Always Free Resources"](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm), checked 2026-12-18.

| Resource | Always Free limit | How we use it |
| --- | --- | --- |
| Ampere A1 (ARM) compute | 1,500 OCPU hours and 9,000 GB hours a month: **2 OCPU and 12 GB of memory** for one VM running all month (or two VMs of 1 OCPU / 6 GB) | One VM: 2 OCPU, 12 GB, the whole k3s cluster |
| AMD micro VMs | 2 VMs, 1/8 OCPU and 1 GB each | Not used (too small); maybe a jump host or uptime probe later |
| Block and boot storage | 200 GB in total, 5 volume backups | ~100 GB boot volume + a data volume for Postgres |
| Outbound traffic | 10 TB a month | Pages and API only; video goes through R2 |
| Load balancers | 1 flexible (10 Mbps) + 1 network LB | Not needed: Cloudflare Tunnel brings traffic in |
| Object storage | 20 GB | Not used: R2 is our S3 storage |

Older guides online say 4 OCPU and 24 GB; the current page says 2 OCPU and 12 GB. Plan for 2 OCPU and 12 GB.

### Does it fit?

Estimated steady memory for launch (prod + small staging):

| Component | Memory |
| --- | --- |
| k3s, Traefik, CoreDNS, cert-manager, Sealed Secrets | ~1 GB |
| Argo CD (core install) | ~0.5 GB |
| Postgres (CloudNativePG, prod + staging) | ~1.5 GB |
| API + worker (prod) | ~1 GB |
| Web (prod) | ~0.5 GB |
| Valkey | 0.25 GB |
| Jitsi (web, prosody, jicofo, JVB) | ~2–3 GB |
| Prometheus, Grafana, Loki (short retention) | ~1.5–2 GB |
| Staging API + web + worker | ~1 GB |
| **Total** | **~9–10 GB of 12 GB** |

Memory fits with little headroom. **CPU is the risk**: Jitsi's video bridge during a live lecture competes with the API on 2 OCPU. Rules that follow from this:

- All CPU requests together must fit 2 OCPU; the root test checks it (budget in [`infra/README.md`](../../infra/README.md#cpu-and-memory-budget)). Staging, logs, dashboards and scans are evicted first (#298).
- Keep staging small (1 replica each) and scale it to zero when not testing.
- Short metric and log retention (7 days).
- Watch CPU during the first live lectures. If the bridge saturates, move Jitsi first (see "Plan B").

## Risks and how we handle them

| Risk | What happens | Handling |
| --- | --- | --- |
| Home region is permanent | Always Free resources exist only in the home region, chosen at sign-up | Pick it carefully (step 2) |
| "Out of host capacity" | Creating the A1 VM fails in busy regions | Retry at other hours or with the retry script in [`infra/oci`](../../infra/oci/). If it never works: Plan B. The Pay As You Go upgrade (step 4) is said to help, but we found no Oracle page that promises it |
| Idle reclamation | Oracle may reclaim Always Free VMs idle for 7 days (CPU p95, network and memory all under 20%) | Low risk: all three must be under 20%, and our memory use alone is far above that |
| Surprise bills | Only possible after a Pay As You Go upgrade: a paid shape or extra storage is charged to the card | Stay on the free account (step 4) |

## Steps

### 1. Sign up

1. Open <https://www.oracle.com/cloud/free/> and choose **Start for free**.
2. Use a mailbox you will keep long-term (not a personal throwaway). Verify the email.
3. Enter the billing address and a card. Oracle verifies the card with a small temporary hold; the Free Tier does not charge it.
4. Account type: **Individual** for now. Moving to the company later is a support request, not a new account.

### 2. Choose the home region

The home region cannot change later. Pick by latency to Egypt and the Gulf:

1. **Saudi Arabia West (Jeddah)** `me-jeddah-1`: first choice, closest to Egypt and the Gulf.
2. **UAE East (Dubai)** `me-dubai-1`: good second choice.
3. **Germany Central (Frankfurt)** `eu-frankfurt-1`: fine latency, but A1 capacity is often short.

Write down the region identifier; Terraform needs it.

### 3. Secure the account

1. Profile > **My profile** > enable **multi-factor authentication** (an authenticator app).
2. Do not create extra admin users yet. Terraform gets its own user in step 7.

### 4. Stay on the free account

**Do not upgrade to Pay As You Go** unless the account owner decides to. On the free account Oracle cannot charge the card: when the trial ends, paid resources stop and Always Free ones keep running.

What the upgrade changes, if it is considered later:

- Always Free resources stay free, and idle servers are no longer reclaimed.
- Anything outside the free limits, created by mistake or not, is charged to the card.
- A budget does **not** stop spending. It only sends an email.

### 5. Only after an upgrade: a budget alert

1. **Billing & Cost Management** > **Budgets** > **Create Budget**.
2. Name `edurima-zero-spend`, target the **root compartment**, monthly amount **$1**.
3. Alert rules:
   - Actual spend above **1%** of the budget: email the account owner.
   - Forecast spend above **100%**: email the account owner.
4. Any alert means something not free is running: check **Cost Analysis** the same day.

### 6. Test A1 capacity (optional, recommended)

Do this early, so a capacity problem shows up weeks before launch, not on launch day.

1. **Compute** > **Instances** > **Create instance**, name `capacity-test`.
2. Image: **Canonical Ubuntu 24.04** (aarch64). Shape: **Ampere** > `VM.Standard.A1.Flex`, 2 OCPU, 12 GB.
3. Keep the default network; skip the SSH key (we only test that it is created).
4. Create. If it fails with "Out of host capacity", try another availability domain, or try again later.
5. Once it is **Running**, **terminate** it and delete its boot volume. Terraform (#2) creates the real server.

### 7. Prepare Terraform access

1. **Identity** > **Compartments** > create `edurima`. Everything we build goes inside it.
2. **Identity** > **Users** > create `terraform`. Add it to a group `terraform-admins` with a policy limited to the `edurima` compartment, for example:
   `Allow group terraform-admins to manage all-resources in compartment edurima`
3. On your laptop, install the OCI CLI and run `oci setup config` for that user. The private key stays in `~/.oci/`; upload only the **public** key to the user's **API keys**.
4. Never send the key file. When Terraform runs in CI (#2), add it with `gh secret set`.

### 8. Report back

Tell the team (or Claude) only:

- The home region identifier.
- That MFA is on, and whether the account is still the free one.
- Whether the capacity test passed.

## Plan B: Hetzner

If A1 capacity never appears, or 2 OCPU is too little for live lectures:

Choose at least **8 vCPU and 16 GB**: the pods' memory requests alone are about 6.4 GiB (measured December 2026), so an 8 GB server is too small. CAX31 (ARM) and CX43 (x86) have that size. Hetzner raised its prices in 2026, so read the current price on its site before deciding.

Our images are multi-arch and the cluster is plain k3s, so the move is: create the VM, run the same bootstrap (#50), point Argo CD at it, restore Postgres from the R2 backup, switch the Cloudflare Tunnel. A cheaper middle step is moving only Jitsi to its own small server.
