# Edurima hosting guide

Configuration snapshot and provider documentation checked: **24 October 2026**.

This guide documents the existing hosting and explains how to move it. Creating this file does not change the website, DNS, hosting provider, or billing. The main project README is separate.

## 1. What is hosted, and where?

The current website is a static coming-soon page: HTML, CSS, JavaScript, images, and the construction game. It does not need a running Python server. Courses, payments, accounts, workshops, and interactive labs are future features.

| Component | Current setup | Where it is managed |
| --- | --- | --- |
| Domain registration | `edurima.com`, purchased from Hostinger; domain only | Hostinger hPanel |
| DNS | Hostinger nameservers: `lunar.dns-parking.com` and `solar.dns-parking.com` | Hostinger → Domains → edurima.com → DNS / Nameservers |
| Website hosting | OpenAI Sites, managed through the Sites integration used to publish this project | Sites in ChatGPT / connected Sites tools |
| Last recorded public hosting URL | https://edurima-coming-soon.mmesbah.chatgpt.site | Sites |
| Published files | Contents of `dist/` | This repository |
| Intended custom domains | `edurima.com` and `www.edurima.com` | Sites domain settings plus Hostinger DNS |
| HTTPS certificates | Provisioned through the hosting service after domain validation | Remote hosting settings; no certificate files in this repository |
| Optional Python server | FastAPI starter in `app/main.py`; **not running on the current static deployment** | Local development or a future Python-capable host |

Think of Hostinger as managing the address and Sites as serving the page. Buying a domain does not automatically buy website hosting. The current deployment uses managed Cloudflare infrastructure through Sites; this is not a Cloudflare account or subscription owned by Edurima.

**Custom-domain status:** on 24 October 2026 at 17:22 Cairo time, Sites confirmed both `edurima.com` and `www.edurima.com` as `active`, with provider status `active` and SSL status `active`. Both ownership TXT records were added by the owner. This records the hosting control-plane result; a canonical-host redirect has not been verified.

## 2. Where does the configuration live?

### In the project

[`../.openai/hosting.json`](../.openai/hosting.json) contains:

```json
{
  "project_id": "appgprj_6ad35558c39481919ac5ac163f5f7e20",
  "static": {
    "directory": "dist"
  }
}
```

- `project_id` identifies the existing remote Sites project.
- `static.directory` identifies the folder whose contents are published.
- [`../dist/`](../dist/) contains the portable website. No frontend build command is required.
- [`../app/main.py`](../app/main.py) and [`../requirements.txt`](../requirements.txt) provide the optional FastAPI server.
- This `hosting/` folder is documentation and is outside the published `dist/` directory.

### Outside the project

Custom-domain associations, validation state, certificates, public-access settings, deployment history, and billing eligibility are managed remotely. Hostinger DNS records also live outside this repository. Editing `hosting.json` alone cannot configure DNS, issue a certificate, or move the website to a different provider.

Sites links local source to its remote project through this manifest. See the official [Sites management documentation](https://learn.chatgpt.com/docs/sites/managing-a-site).

To update the existing hosted page, edit `dist/`, preview it, then publish a new version to the existing Sites project through Sites. Saving local files alone does not update the public website. Ask the connected Sites integration to inspect the existing project before publishing; do not create a replacement project unnecessarily.

## 3. Current costs and payment plan

- **Hostinger:** domain registration and renewal remain payable to Hostinger. Check hPanel for the actual renewal price, tax, expiry, and auto-renewal settings. No Hostinger hosting plan was purchased in this setup.
- **Sites:** official documentation currently says Sites is included with eligible ChatGPT plans during public beta; eligibility depends on plan, region, and workspace settings. This setup did not involve purchasing a separate hosting subscription. The exact account subscription, allowance, and future pricing are not established by this repository. Check the account/workspace billing settings before relying on long-term availability. [Official Sites pricing](https://learn.chatgpt.com/docs/pricing).
- **Cloudflare:** the managed infrastructure used by Sites does not imply a separate Edurima Cloudflare bill or dashboard account.
- A free hosting plan elsewhere does not make the domain renewal free. Future video streaming, paid content, databases, AI usage, and live lab compute have separate costs.

Do not interpret the present beta arrangement as guaranteed free hosting forever.

## 4. Current Sites DNS configuration

These are the **last provider-supplied values for this particular project**, recorded during setup. Refresh them from Sites before completing or repairing the connection: verification values may change. They were not generated by FastAPI or derived from the domain name.

In Hostinger, record names below are relative to `edurima.com`; Hostinger adds the domain suffix. `@` means the domain itself. Use plain values without Markdown backticks or extra quotation marks.

| Type | Name in Hostinger | Value | TTL |
| --- | --- | --- | --- |
| A | `@` | `162.159.143.30` | `60` |
| A | `@` | `172.66.3.26` | `60` |
| CNAME | `www` | `custom-domains.chatgpt.site` | `300` |
| TXT | `_openai-site-verification` | `openai-site-verification=1c2hlm6FXLElYvoptkYJ3WBFzgXEtkPHa5FFbUZ6h_A` | Default |
| TXT | `_cf-custom-hostname` | `ad31607f-a9f3-4afa-885c-dda737cc2f4f` | Default |
| TXT | `_openai-site-verification.www` | `openai-site-verification=Z8a-JmtrFsxlaVBk972At5wTlYixj7HFfms0q79Q0WU` | Default |
| TXT | `_cf-custom-hostname.www` | `9c31dca4-0071-4d80-98f2-2ded2828c286` | Default |

The screenshots confirmed the two A records. The `www` CNAME was subsequently reported updated; verify the live DNS rather than assuming every row above is already saved. Both OpenAI ownership TXT records were confirmed saved, and Sites subsequently confirmed both domains active. The Cloudflare certificate-validation TXT rows above are historical setup values; they were no longer requested in the final active-status responses. Do not add them again unless the host requests them. The old parking A record, `2.57.91.91`, was replaced and is not part of the intended Sites setup.

- **A:** sends requests for a hostname to an IPv4 address. The two A records here are intentional provider instructions.
- **CNAME:** aliases a hostname to a provider-controlled hostname.
- **TXT:** publishes domain-ownership or certificate-validation proof. These are public DNS values, not an application password.
- **TTL:** cache duration in seconds, not a deadline for certificate issuance.

### Connection procedure (completed; retain for troubleshooting)

Both domain connections and HTTPS are now active according to Sites. The following describes the setup procedure if reconnection is ever needed; it is not a request to repeat completed DNS changes.

1. Open the existing site in Sites and inspect both custom domains. Refresh the required DNS instructions.
2. Open Hostinger → Domains → edurima.com → DNS / Nameservers → DNS records.
3. Compare saved records with the current Sites instructions. Add missing validation records. Avoid duplicating an already correct TXT record.
4. Keep the two required Sites A records and the required `www` CNAME; remove a conflicting old parking record only if it still exists. Preserve unrelated email and verification records.
5. Return to Sites and run its domain verification/refresh action for both names.
6. Wait for DNS validation and certificate provisioning to finish. Confirm that Sites reports both domains and HTTPS active before announcing the custom URL.
7. Open both `https://edurima.com` and `https://www.edurima.com`. Choose one canonical hostname and configure a redirect through the host if supported.

`ERR_SSL_VERSION_OR_CIPHER_MISMATCH` during this process can mean the hostname has no usable certificate yet. DNS pointing at the host is only one part of setup. Check missing TXT records and the host's SSL state; do not bypass browser certificate checks. Use the provider URL while resolving the custom-domain connection.

## 5. Free hosting alternatives

The following options fit the **current static page**. Free plans have limits and changing terms; check the linked provider pages when signing up.

| Option | Free offering checked on the date above | Fit for Edurima |
| --- | --- | --- |
| Netlify Free | $0 plan, custom domains and SSL, 300 credits/month. Projects pause when credits run out until the next billing cycle. | Simple manual upload; can keep Hostinger DNS. Monitor usage. |
| Cloudflare Pages Free | 500 builds/month, 20,000 files/site, 25 MiB maximum per asset. | Good static-site option. Using the root domain requires Cloudflare authoritative DNS. |
| Render Free web service | Python-capable preview service; sleeps after 15 minutes idle and has other restrictions. Render advises against production use of free instances. | Optional FastAPI experiment, not a dependable full-platform production plan. |

Sources: [Netlify pricing](https://www.netlify.com/pricing/), [Netlify credit exhaustion](https://www.netlify.com/pricing/pro-vs-free/), [Cloudflare Pages limits](https://developers.cloudflare.com/pages/platform/limits/), [Render Free restrictions](https://render.com/docs/free).

**Recommendation for the simplest move:** Netlify manual deployment, retaining Hostinger DNS. **Alternative:** Cloudflare Pages if you are comfortable moving DNS management to your own Cloudflare account. Neither migration needs a FastAPI rewrite.

Two commonly suggested free options need care for this business: [Vercel Hobby](https://vercel.com/docs/plans/hobby) is restricted to personal, noncommercial use; [GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits) restricts using it to run an online business or facilitate commercial transactions. Do not select these as the free home of the planned paid education/services platform without checking eligibility. Using GitHub to store source code is a separate matter.

## 6. Before any migration

1. Export the complete Hostinger DNS zone using **Export** on the DNS page. Save screenshots of nameservers and records as well. Include MX, SPF, DKIM, DMARC, CAA, and any existing subdomains.
2. Save a copy of the complete local project. Keep the old Sites deployment and custom-domain mappings available during the move.
3. Sign up for the destination using an account controlled by Edurima. Record which account owns the project; keep passwords and access tokens in a password manager, not this file.
4. Publish and test on the destination's temporary URL **before changing DNS**.
5. At cutover, replace the old website routing records with the new host's records. Do not leave old and new provider A records mixed together.

From the **project root**, preview the files that will be uploaded:

```sh
python3 -m http.server 8080 --directory dist
```

Open `http://localhost:8080` and stop the server with Ctrl+C when finished. The upload must contain `index.html` at its root. Upload `dist/`, not the whole repository, `.git/`, `.venv/`, or any secrets.

## 7. Migration A: Netlify, keeping Hostinger DNS

### A. Publish a preview

1. Sign in to your own Netlify account and select the Free plan, checking its current terms and allowance.
2. Open [Netlify Drop](https://app.netlify.com/drop) and drag in this project's `dist` folder.
3. Save the assigned `*.netlify.app` URL and project name. Test the page, images, game, and social links there.
4. For subsequent manual updates, open this same project's **Deploys** page and upload the updated `dist` folder to its deploy dropzone.

This page needs no build command. Netlify documents both initial uploads and updates in [Create deploys](https://docs.netlify.com/deploy/create-deploys/).

### B. Connect the domain

1. In Netlify **Domain management → Production domains**, add `edurima.com`; confirm that `www.edurima.com` is also listed.
2. Select **Pending DNS verification** and copy the DNS instructions specifically shown for this project.
3. Keep the Hostinger nameservers. In Hostinger DNS, replace both old Sites A records at `@` with the apex record(s) Netlify requests. Replace `www` with the requested CNAME target. Resolve conflicting website AAAA records if the new provider flags them.
4. Add any ownership verification Netlify requests. Preserve email records.
5. Return to Netlify, verify DNS, and wait for HTTPS on both names. Set the preferred primary hostname and confirm the other redirects to it.

Use the dashboard's current targets rather than copying Sites IPs or guessing an address from the preview URL. See [Netlify external DNS instructions](https://docs.netlify.com/manage/domains/configure-domains/configure-external-dns/).

### C. Optional automatic deployments

Manual uploads do not require GitHub. If you later want automatic deployment, create a repository in your own Git account, push the source, and import it into Netlify. At the time of inspection, this local checkout had no configured Git remote; do not assume a GitHub repository already exists.

Use these project-specific settings when importing:

| Setting | Value |
| --- | --- |
| Base directory | Repository root |
| Build command | Leave empty; no frontend build needed |
| Publish directory | `dist` |
| Production branch | The branch you choose for releases |
| Environment variables | None needed for the current static page |

Inspect `git remote -v` before adding a remote. Do not overwrite another remote or publish credentials. A push to the configured production branch will then trigger deployment through the provider's Git integration.

## 8. Migration B: Cloudflare Pages

### A. Publish a preview

1. Create/sign in to your own Cloudflare account.
2. In **Workers & Pages**, create a **Pages** project and select **Direct Upload / upload assets**.
3. Choose an available project name and upload `dist`, with `index.html` at the upload root. Deploy and test the assigned `*.pages.dev` URL.
4. Upload future versions to the same Pages project.

Direct Upload projects cannot later be converted to Git-integrated projects; create with Git integration instead if you want automatic deployments from the start. For this repository, use no framework, `dist` as the output directory, and no application compilation step. A new project would be needed to change that integration mode later. [Direct Upload documentation](https://developers.cloudflare.com/pages/get-started/direct-upload/).

### B. Move DNS management for the root domain

Cloudflare Pages requires `edurima.com` to be an active zone in the same Cloudflare account when using the root domain. Registration and renewal can remain at Hostinger. [Pages custom-domain requirements](https://developers.cloudflare.com/pages/configuration/custom-domains/).

1. Add `edurima.com` as a domain/zone in your Cloudflare account and select its Free DNS plan.
2. Review imported DNS against your Hostinger export. Recreate missing email and other service records; automatic scanning may miss records.
3. Follow Cloudflare's DNSSEC transition instructions if DNSSEC is enabled, including removing the old registrar DS record before changing nameservers where instructed.
4. Copy the two nameservers assigned to **your** Cloudflare zone.
5. In Hostinger → DNS / Nameservers → **Change Nameservers**, replace the Hostinger pair with that assigned pair. Do not copy example nameservers.
6. Wait for Cloudflare to report the zone active. DNS edits now belong in Cloudflare rather than the inactive Hostinger zone. Re-enable DNSSEC using Cloudflare's instructions after the transition if desired.

See [Cloudflare nameserver setup](https://developers.cloudflare.com/dns/zone-setups/full-setup/setup/).

### C. Attach both names to Pages

In the Pages project, open **Custom domains → Set up a domain**. Add `edurima.com` and `www.edurima.com`. Follow its generated DNS changes, replacing conflicting old Sites web records. Wait for both domain connections and certificates to become active, then configure and test a canonical-host redirect.

For **www only**, Cloudflare Pages permits external DNS: add the custom domain to Pages first, then set Hostinger's `www` CNAME to the assigned `*.pages.dev` target. That alone does **not** connect the bare `edurima.com`; use the full DNS move above for both names. [Custom-domain setup](https://developers.cloudflare.com/pages/configuration/custom-domains/).

## 9. Verify the migration and preserve a rollback

Check all of the following before retiring the previous hosting:

- Both `https://edurima.com` and `https://www.edurima.com` open without certificate errors.
- The chosen primary hostname receives the other hostname's redirect without a loop.
- The logo, slogan, construction announcement, game, social links, and coming-soon services render correctly on desktop and mobile.
- The game can be played, reset, and paused; browser refresh still loads the page.
- Email still works if configured. New DNS records appear through multiple public resolvers.

Optional read-only terminal checks on macOS:

```sh
dig +short NS edurima.com
dig +short A edurima.com
dig +short CNAME www.edurima.com
dig @1.1.1.1 +short A edurima.com
dig @8.8.8.8 +short A edurima.com
curl -I https://edurima.com
curl -I https://www.edurima.com
```

Compare DNS results with the new provider's instructions. `curl` helps inspect HTTP/HTTPS responses; it does not replace checking the page in a browser. DNS caches and nameserver changes can take time, and a 60-second record TTL does not guarantee every part of the move completes in 60 seconds.

If something fails, restore the previous website DNS records from the pre-migration export. If nameservers were changed, restoring the old delegation also requires the old DNS zone to remain intact and DNSSEC settings to match. Recheck Sites domain validation and SSL; the recorded active status does not guarantee immediate HTTPS recovery after a future DNS rollback. The recorded provider URL can serve as a temporary access path if still available.

After the new host is stable, stop publishing the old Sites project. Remove obsolete Sites domain mappings and validation TXT records only after confirming they are no longer needed. Keep a rollback window before deleting anything. `.openai/hosting.json` remains a Sites pointer; changing its project ID does not configure Netlify or Cloudflare Pages. Archive/remove that linkage deliberately if retiring Sites, and update this guide with the new owner account, project, URL, DNS, costs, and deployment procedure.

## 10. When FastAPI and the full platform are needed

Static hosting serves the current page without executing `app/main.py`. A traditional FastAPI/Uvicorn service needs a Python-capable host or container service. The static migration steps above do not deploy a Python backend.

For a local Python preview, run from the project root:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open `http://localhost:8000`; the health endpoint is `/api/health`.

For an optional **Render Free preview**, push the source to your own repository, create a Python Web Service, connect that repository, choose Free, and use:

| Setting | Value for this repository |
| --- | --- |
| Root directory | Repository root |
| Build command | `pip install -r requirements.txt` |
| Start command | `uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| Health check | `/api/health` |

Here `$PORT` is expanded by the host's shell. Use a supported Python version compatible with the project; do not use `--reload` on a hosted service. Test its assigned URL before configuring any custom domain. This starter serves both the static page and its health API, but it still contains none of the planned course/payment functionality. [Render FastAPI deployment](https://render.com/docs/deploy-fastapi).

Render Free sleeps after inactivity and has resource/persistence restrictions; it is for evaluation. Plan production hosting, durable storage, backups, authentication, payment handling, video delivery, and isolated lab compute separately. See [Render Free limitations](https://render.com/docs/free).

A future arrangement can keep the frontend on static hosting and run FastAPI at `api.edurima.com`. That requires explicit backend DNS, HTTPS, frontend API configuration, and appropriate CORS/authentication settings. No such backend is configured today, and no promise is made that the complete production platform can run on free tiers.
