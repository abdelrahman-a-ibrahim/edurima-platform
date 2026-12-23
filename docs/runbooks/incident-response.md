# Incident response runbook

> When something goes wrong, follow this plan instead of improvising. Order: **declare → contain → rotate secrets → restore → notify → post-mortem**. Rules behind it: [`docs/architecture/security.md`](../architecture/security.md) §10 and [`docs/security/privacy.md`](../security/privacy.md).

Edurima is run by a small team, so one person often holds every role. Write down what you do and when, as you go: the timeline is needed for the notice to the regulator and for the post-mortem.

## 1. Declare and pick a severity

Anyone who sees a problem declares an incident. Start a timeline at once: a private note or an issue labelled `incident`. **Never put secrets, passwords or personal data in it.**

| Severity | Meaning | Examples | Respond |
| --- | --- | --- | --- |
| **SEV1** | Personal data or money exposed, or the platform is down during a live lecture or sale | Database dump leaked; a secret in a public place; payments confirmed without paying; site down during the pre-sale | Now, any hour. Drop everything |
| **SEV2** | A security control is broken but nothing is known to be exposed, or a main flow fails | Students can open another cohort's lecture; login or checkout broken for many users; backups failing | Within 1 hour |
| **SEV3** | Limited impact, workaround exists | One email template broken; a page slow; one student cannot join | Next working day |

If unsure, pick the higher severity. You can lower it later.

**Roles** (one person may hold several):
- **Lead:** decides, keeps the timeline, owns the incident until it is closed.
- **Fixer:** does the technical work.
- **Communicator:** talks to students, the payment provider and the regulator. For a data breach this is the owner (privacy contact).

## 2. Contain

Stop the damage first, investigate second. Keep evidence: don't delete logs, pods or database rows that show what happened.

| Situation | Contain by |
| --- | --- |
| Bad release | Roll back: `git revert` the merge on `main` and let Argo CD sync, or roll the Argo CD application back to the previous revision |
| Account taken over | Deactivate the user (`UPDATE users SET is_active = false WHERE id = '<user id>'`; they can't log in or refresh), revoke their sessions (below), then reset their password and MFA before turning the account back on |
| Abuse from some addresses | Block them in the Cloudflare WAF; tighten rate limits |
| Leaked or suspected secret | Rotate it at once (section 3); rotate first, clean up second |
| Payment problem | Pause checkout with a Cloudflare rule that serves a maintenance page on `/*/checkout*` and blocks the API's checkout and webhook paths; check orders against the payment provider dashboard before confirming any seat |
| Leaked recording | Remove the recording in admin (deletes the file; old signed URLs die within `MEDIA_URL_TTL_SECONDS`, 5 minutes by default); trace the source with the forensic watermark (phase 2) |
| Whole site at risk | Scale the web Deployment to 0 and show a Cloudflare maintenance page; the database stays untouched |

**Log everyone out** (stolen session tokens, a leaked `JWT_SECRET`, or a large account takeover). Access tokens last 15 minutes and refresh tokens are stored in the database, so revoking every refresh-token family logs everyone out within 15 minutes. Rotate `JWT_SECRET` as well to end it at once:
```sql
-- Revokes every active session in the tenant; users log in again.
UPDATE auth_refresh_tokens SET revoked_at = now()
WHERE revoked_at IS NULL AND tenant_id = '<tenant id>';
```
A single user can use "Log out of all devices" (`POST /auth/logout-all`) after they regain access.

## 3. Rotate secrets

Rotate every secret the attacker could have seen, not only the one you know leaked. Never paste a secret in chat, an issue or a commit. Production secrets live in the sealed Secret `edurima-api` (#54): create the new value, seal it with `kubeseal`, commit the sealed file, and let Argo CD sync and restart the pods.

| Secret | Where to rotate | Effect of rotating |
| --- | --- | --- |
| `JWT_SECRET` | Generate new: `python -c "import secrets;print(secrets.token_urlsafe(48))"` | All access tokens die; users refresh silently with their refresh token |
| `MFA_ENCRYPTION_KEY` | Generate new (same command, 32 bytes) | Existing TOTP secrets can't be read any more: every admin and instructor resets MFA and enrols again. Only one key is supported, so plan this together with the staff |
| `DATABASE_URL` password | Change the PostgreSQL role password, then the secret | Brief reconnect of the API and worker |
| `S3_ACCESS_KEY_ID` / `S3_SECRET_ACCESS_KEY` | Cloudflare R2: create a new API token, update the secret, then delete the old token | Signed URLs made with the old key stop working; players renew silently |
| `JITSI_APP_SECRET` (a different one per environment) | Jitsi Prosody config and the API secret, together | Join tokens already issued stop working; students press Join again |
| `SMTP_USERNAME` / `SMTP_PASSWORD` | Brevo: new SMTP key, delete the old one | Emails queue in the outbox until the new key is live |
| Paymob API key and HMAC secret | Paymob dashboard (#18), then the secret | Webhooks with the old HMAC are refused, so rotate both sides together |
| Sealed Secrets key | Re-key the controller and re-seal every secret | Only if the controller's private key leaked |
| GitHub tokens, Cloudflare, Oracle, Tailscale | Each provider's console; check their audit logs for use | Re-run CD if a deploy token changed |

After rotating, check the provider's logs for use of the old secret between the leak and the rotation.

## 4. Restore

Use a restore only when data is lost or can't be trusted. A security hole alone is not a reason to restore.

1. Decide the restore point: the last moment before the damage. Database backups are base backups plus continuous WAL archiving to R2, so any point in time inside the retention window can be restored (#6).
2. Restore into a **new** cluster or database, never over the live one. Keep the damaged database for evidence.
3. Check the restored data: row counts, latest orders and enrollments, a test login.
4. Point the API at the restored database (secret change, Argo CD sync) and run `alembic upgrade head` if the schema is behind.
5. Compare paid orders with the payment provider for the gap between the restore point and now. Restore lost enrollments by hand.
6. Recording files are in R2 and are not part of the database backup. A restored lecture may point to a deleted file: remove the recording in admin and upload it again.

The step-by-step restore commands live with the database setup (#6). They must be tested once before launch.

## 5. Notify

**Personal data breach (Egypt PDPL, Law 151 of 2020):** the owner notifies the Personal Data Protection Center **within 72 hours** of finding out, and tells the people affected. Start the clock at discovery, not at the end of the investigation. A first notice with what is known is better than a late complete one.

The notice states:
- what happened and when it was found;
- which data and roughly how many people;
- what we did to contain it, and what people should do (change password, watch for phishing);
- a contact: support@edurima.com.

| Who | When | How |
| --- | --- | --- |
| Data Protection Center | Within 72 hours for a personal-data breach | Official channel; keep a copy |
| Affected students | As soon as there is something useful to say, in English and Arabic | Email from support@edurima.com; a banner for wide outages |
| Payment provider | At once for anything touching payments or webhooks | Paymob support |
| Instructors | When their lectures or accounts are affected | Direct message |

For outages without a data breach, tell students on the affected cohorts what happened and when the lecture will be made up.

## 6. Close and learn

Close the incident when the damage is stopped, secrets are rotated, data is correct and notices are sent. Within **5 working days**, write a blameless post-mortem: it looks at what in the system let this happen, not at who made a mistake. Turn every action into a GitHub issue with an owner.

### Post-mortem template

```markdown
# Post-mortem: <short title>

- **Date / duration:** <start> to <end> (Africa/Cairo)
- **Severity:** SEV1 | SEV2 | SEV3
- **Lead:** <name>
- **Status:** draft | final

## Summary
Two or three sentences: what happened, who was affected, how it was fixed.

## Impact
Users affected, data exposed (types, count), money involved, lectures missed.
Notices sent (regulator, students, provider) and when.

## Timeline
| Time | Event |
| --- | --- |
| HH:MM | First signal (alert, report) |
| HH:MM | Incident declared, severity |
| HH:MM | Contained |
| HH:MM | Secrets rotated / data restored |
| HH:MM | Closed |

## Root cause
What in the system allowed it. Ask "why" until you reach something we can change.

## What went well / what went badly
- ...

## Actions
| Action | Issue | Owner | Due |
| --- | --- | --- | --- |
| ... | #... | ... | ... |
```

Keep finished post-mortems in `docs/runbooks/post-mortems/` (`YYYY-MM-DD-title.md`). Remove personal data before committing.

## Related
- Security alerts that start most incidents: failed-login spikes, webhook signature failures, WAF events (#154).
- Secret scanning and what to do when gitleaks finds a secret: [`docs/security/README.md`](../security/README.md).
- Retention of logs and backups: [`docs/security/privacy.md`](../security/privacy.md).
