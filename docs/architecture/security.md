# Security principles

These rules are **binding**. The target is **OWASP ASVS level 2** for the API and web app, and least privilege everywhere. Every layer assumes the layer in front of it can fail (defence in depth).

## 1. Network and edge

- **Cloudflare in front of everything:** DDoS protection, WAF managed rules, bot protection on login and checkout, TLS 1.2+ only, HSTS.
- **Origin is hidden:** the VM accepts web traffic only through a **Cloudflare Tunnel** (no public 80/443) or from Cloudflare IP ranges only.
- **No public SSH:** admin access goes through Tailscale (zero-trust VPN). SSH keys only, root login disabled.
- **OS hardening:** unattended security updates, ufw default-deny, fail2ban, CIS-style baseline in cloud-init.

## 2. Kubernetes (k3s)

- **Pod Security Standards: `restricted`** (enforced, see `infra/k8s/platform/namespaces/`) on app namespaces: non-root, read-only root filesystem, no privilege escalation, dropped capabilities, seccomp `RuntimeDefault`.
- **NetworkPolicies default-deny:** only explicitly allowed flows (web → api, api → db/pgbouncer, api → valkey, egress allow-list for providers). The platform namespaces (monitoring, jitsi, trivy-system) deny incoming connections from other namespaces except Traefik and Prometheus where needed (#299).
- **RBAC least privilege:** per-app service accounts, no cluster-admin for workloads; Argo CD scoped to its namespaces.
- **Secrets:** Sealed Secrets in git, etcd secrets encryption on, rotation runbook. Later: External Secrets + a cloud secret manager.
- **Policy as code:** Kyverno blocks images without digests and privileged pods, and enforces resource limits.
- **Runtime and image scanning:** Trivy Operator for in-cluster vulnerability reports, rescanned daily, with an alert on fixable CRITICAL findings (`infra/k8s/platform/trivy-operator`, #146); Falco for runtime alerts (phase 2).

## 3. Supply chain and CI/CD

- Branch protection on `main`: PR required, checks must pass, no force pushes.
- GitHub secret scanning and push protection, Dependabot/Renovate, `pip-audit` and `pnpm audit`, Trivy image scan (fail on HIGH/CRITICAL), Semgrep SAST.
- Base images pinned by digest; images signed with **cosign** and an SBOM attached; Kyverno verifies signatures before running.
- GitHub Actions use **OIDC** for cloud access (no long-lived keys) and pinned action SHAs.

## 4. Application (API and web)

- **Authentication:** argon2id hashing, email verification, breached-password check (HIBP k-anonymity), lockout and rate limits, **TOTP MFA required for admins, instructors and the staff of organisations** (every other adult account can turn it on).
- **Sessions:** short-lived access token + rotating refresh token in `HttpOnly; Secure; SameSite=Lax` cookies; refresh-token reuse detection; "log out all devices".
- **Tenants:** PostgreSQL row-level security on every tenant table is a second lock behind the query filters (#37, `apps/api/src/edurima/core/README.md`). It fails closed.
- **Authorization:** every query scoped by `tenant_id` and owner. Object-level checks on every endpoint prevent IDOR (one student reading another's data); tests cover them.
- **Input/output:** Pydantic validation on every input; ORM-parameterised SQL only; strict CSP, no inline scripts; output encoding by React.
- **CSRF** protection on cookie-authenticated writes; strict CORS allow-list.
- **File uploads** (InstaPay proof, admin videos): type and size validation, stored in **private** buckets, served only via signed URLs, antivirus scan (ClamAV) for user uploads.
- **Audit log:** every admin action (mark paid, refund, enrollment change, price change) recorded with who, what, when, and IP.
- **Errors:** no stack traces or internal details in responses; problem+json with a request ID.

## 5. Payments

- Card data never touches our servers (Paymob hosted checkout) → minimal PCI scope (SAQ A).
- **The server decides the price**; the client sends only the item ID and coupon code.
- Webhooks: HMAC verification, replay protection, idempotency on the provider reference, and reconciliation against the provider API.
- Manual InstaPay approvals need an admin with MFA and are audit-logged.

## 6. Data protection and privacy

- TLS everywhere, including in-cluster for the database. Encryption at rest for volumes, R2 and backups (encrypted with age before upload).
- Collect the minimum personal data; retention policy; export and delete on request.
- Compliance: Egypt's **Personal Data Protection Law (No. 151 of 2020)** and GDPR basics for international students; privacy policy and cookie notice.

## 7. Content protection: live sessions, recordings, course material

**The goal:** make piracy hard, and make any leak **traceable to the student who leaked it**. No technology can fully stop someone filming a screen with a phone, so we combine prevention, deterrence and enforcement.

### Access rights vs. technical tokens (important)
- **Access rights** come from the enrollment and last as long as it does: unlimited replays of recordings, rejoining live sessions after a disconnect, pausing and resuming at any time.
- **Technical tokens** (join JWTs, signed media URLs, DRM licences) are short-lived tickets that the client **renews silently in the background** while the user is entitled. Their lifetime is **never** tied to the session length or the video length. They only stop a copied link from working elsewhere.
- **Live join window:** from 15 minutes before the start until the **instructor ends the session** (not the scheduled end), plus a grace period. Overruns never kick anyone out; reconnects get a fresh token automatically.

### Live sessions
- **No public meeting links.** Students click "Join" on the platform; the API checks enrollment and the time window and issues a **personal, short-lived token**.
- Delivery: self-hosted **Jitsi with JWT authentication** (or LiveKit), so rooms only accept valid tokens and a shared link is useless to anyone else. Staging signs with its own key and issuer, which the production Jitsi refuses (#301).
- One active join per student; the instructor sees names and can remove anyone.

### Recordings and videos
- **Never on public or unlisted YouTube.** Videos live in **private R2**, streamed as **HLS with AES-128 encryption**. The decryption key is served by the API only to enrolled, logged-in users.
- **Short-lived signed URLs** (minutes). The API checks login, enrollment and release date on every playlist and key request, then signs the segment addresses for storage; the player renews them silently (#14). No edge worker is needed: a copied address dies within minutes, and the segments are encrypted.
- **No visible watermark (product decision, 2026-12-13).** Viewing must stay clean and comfortable. Leaks are traced with an **invisible forensic watermark** instead (see below).
- **Concurrent device limit (#168):** at most 2 live sessions per student account. A third login is refused with a clear message; the student may choose to sign out the least recently used device and continue. Logins from too many IPs or countries in 24 hours raise an account-sharing alert (log and metric).
- **Abuse detection:** alert on one account streaming from many IPs or countries, or unusual download volume.
- No download button; right-click and devtools hints disabled. These are minor speed bumps, not real protection.
- **Anti screen-recording:** see the next section (DRM, mobile and desktop apps with OS-level capture blocking).

### Anti screen-recording layer
A web page **cannot detect** screen-recording software: browsers expose no such API, by design. What actually works:

| Layer | Where | Effect | Cost |
| --- | --- | --- | --- |
| **DRM** (Widevine, FairPlay, PlayReady) via a multi-DRM video provider | Web | On many browser/OS combinations (e.g. Safari/FairPlay, Edge/PlayReady, Android with hardware Widevine) the protected video appears **black** in screenshots and recordings. Coverage is not 100% on every desktop browser. | About $300 a month; provider and trigger in [ADR 0003](../adr/0003-drm-provider-and-trigger.md) |
| **Mobile app** (React Native / Expo) | Android | `FLAG_SECURE`: the OS blocks screenshots and screen recording of the player. Reliable. | Free |
| **Mobile app** | iOS | Detects capture (`UIScreen.isCaptured` / capture notifications): pause playback, show a warning, log the event against the account. Reliable. | Free |
| **Desktop app** (Electron/Tauri) | Windows, macOS | Window content protection (`setContentProtection`, `WDA_EXCLUDEFROMCAPTURE`): recorders capture a black window. | Free |
| **Invisible forensic watermark** (A/B segment variants) | All recordings | Nothing visible to the student. Each viewer gets a unique sequence of two imperceptibly different HLS segment variants that encodes their account, so a leaked copy, even a phone-camera recording of the screen, can be traced to the account. Built (#165) but off until a person has checked it by eye and with a real phone: [runbook](../runbooks/leaked-recording.md). | Free to build (ffmpeg + our packager; about 2× storage); a paid provider is an alternative |
| Soft web signals | Web | Done in both players (#172): pause when the tab is hidden or the window loses focus, a note when developer tools look open, no right-click menu. Deterrence only, not protection: a page can't see recording software, and the devtools check is a guess. | Free |

**Policy for premium content:** once the apps exist, the highest-value recordings can be set to **"app only"** (watched only in the mobile or desktop app), where blocking is enforced by the OS. The switch and the server-side refusal exist already (#170); the admin panel shows the switch once the `apps` feature is on, because before that nobody could watch. Capture events are logged per account and repeated attempts put it on an admin list for review (#169, `protection` module); nothing is blocked automatically.

**Content protection = invisible watermark + recording blocker.** No visible marks anywhere. Recordings get the forensic watermark and the recording blocker (DRM on the web, OS-level blocking in the apps).

**Live sessions:** WebRTC (Jitsi) can't be DRM-protected or forensically watermarked in real time. Protection is the personal JWT join, attendance tracking and the terms of service. Once the apps exist, live sessions can be joined **in-app only**, where OS-level capture blocking applies. Honest limit: at launch (web only) a live session can't be blocked from being recorded.

### Course materials (slides, labs)
- Served via signed URLs only; PDFs carry an **invisible** per-student mark (metadata plus hidden text) added at download time.

### Enforcement
- Terms of service forbid sharing; a leak leads to account termination with no refund.
- Takedown process for leaked content (Telegram channels, Google Drive, YouTube), using the forensic watermark to identify the source account.

## 8. Detection and response

- Security alerts (#154, `infra/k8s/platform/monitoring/alerts-security.yaml`): failed-login spikes, wrong second-factor codes, refused webhooks, staff sign-ins from a new country. Admin actions are in the audit log. WAF events need a Cloudflare notification (#142).
- Incident response runbook: contain → rotate secrets → restore → notify affected users ([`docs/runbooks/incident-response.md`](../runbooks/incident-response.md)).
- **Before launch:** ASVS review and an internal pentest of auth, payments and content access. **Before selling the LMS:** an external penetration test.
