# `auth` module

> Status: accounts, verification, sessions, password reset, roles, rate limits, breached-password check and refresh-token reuse detection and TOTP two-step sign-in for admins and instructors are done (#76-#81, #149, #150, #151). Coming: Google sign-in (#82), turning on two-step sign-in from student settings.

## Purpose
Who you are and what you may do: accounts, email verification, login sessions, password reset and roles. Every other module relies on this module's dependencies to protect its endpoints.

## Features
| Feature | How it works |
| --- | --- |
| Sign-up | Unverified account + verification email. Same `202` answer whether or not the email exists (no account enumeration). |
| Email verification | Single-use token (random 256-bit, stored as SHA-256), valid 48 h; a new one invalidates older ones. Login is blocked until verified. |
| Login | argon2id check; the same timing and error for unknown email and wrong password; hash upgraded automatically when parameters change. |
| Log in as an instructor | `as_instructor: true` (#482) refuses accounts that don't teach with `403 not_instructor`, after the password was right, so it tells a stranger nothing. An admin's account may pass. It only guides people to the right pages; what an account may do still depends on its role. |
| Children's accounts | `managed.py` (#373), used by `family`: a username instead of an email, owned by a guardian (`users.guardian_id`). Messages go to the guardian. The child can't delete the account or change the name. `users.awaiting_consent` stops login and session renewal (`consent_needed`). |
| Sign in with Google | Optional (#82), on when a Google client is configured. Finds the account by Google's permanent id, links it by email, or creates a student. Students only: staff keep password plus authenticator. See below. |
| Sessions | Short-lived JWT access token (15 min) + rotating opaque refresh token, both in HttpOnly cookies; refresh cookie only sent to `/auth`. Students: 30 days, renewed on every refresh. Admins and instructors: 12 hours from login, never extended, then log in again with MFA (ASVS 3.3.2, #252). |
| Device limit | Students can be signed in on at most `MAX_DEVICES` (2) devices (#168). A third login is refused with `409 device_limit`; resending it with `sign_out_oldest: true` ends the least recently used session and continues. Signing in again on the same browser replaces that browser's session, and logging out frees the slot. Staff are exempt (MFA plus 12-hour sessions). See below. |
| Account-sharing alert | At each student login, the distinct IP addresses and countries of the user's tokens in the last 24 hours are counted. At `SHARING_ALERT_IPS` or `SHARING_ALERT_COUNTRIES` the API logs `account_sharing_suspected` and increments `auth_account_sharing_suspected_total`. Nothing is blocked automatically. |
| Where I'm signed in | `sign_ins.py` (#468): the owner sees every live session (browser, system, country, first and last use) and ends one or all the others. A sign-in from a browser that is new to the account is emailed. See below. |
| Security signals | Failed sign-ins are counted per step (`auth_login_failures_total`: `password`, `mfa`). A staff sign-in from a country the account has not used before logs `staff_new_location` and raises `auth_staff_new_location_total`; it needs the Cloudflare country header. Both feed the alerts of #154. |
| Refresh reuse detection | Replaying an already-rotated refresh token revokes the whole session family; a 10-second grace window tolerates two tabs refreshing at once. |
| CSRF | Double-submit: state-changing requests authenticated by cookie must send `X-CSRF-Token` equal to the `edurima_csrf` cookie. Bearer tokens (future apps) are exempt. |
| Logout / logout everywhere | Revokes this session family / all of the user's families. |
| Password reset | Single-use 30-minute link; setting a new password signs out every device and verifies the email. |
| Change password | Logged-in users change it from Settings with the current password (ASVS 2.1.5, #251). Other devices are signed out; this one stays. Rate limited to 5 tries per 15 minutes per user. Wrong current password is a 400 `wrong_password` (not 401, so the web app keeps the session). |
| Change email (#435) | `POST /auth/email/change` takes the new address and the password, and sends a 48-hour, single-use link to it; nothing changes before `POST /auth/email/confirm`. The answer is the same for an address that has an account, which gets nothing. The old address is told twice, with the new one masked: when it is asked for and when it is done. Confirming ends every other session and every other open link. A new password cancels a change that waits, so whoever knew the old one gains nothing. A linked Google account stays linked (it is found by its permanent id). An account without a password sets one first; a child's or school's account is refused. The seed looks for its admin by email: run it with the new address after an admin changed theirs. |
| Security emails | Changing or resetting the password publishes `auth.password_changed`, and the owner gets a "your password was changed" email with a reset link (ASVS 2.2.3). |
| Password rules | 12-128 characters (ASVS 2.1.1, #250; older shorter passwords still log in), must not contain the email name, must not appear in known breaches (HIBP k-anonymity; fails open if HIBP is down). |
| Rate limits | Per IP and per email on sign-up, login, verify, resend and reset, shared across replicas through Valkey; `429` with `Retry-After`. |
| Two-step sign-in (MFA) | Admins and instructors (and anyone who turned it on) must enter a 6-digit authenticator code (TOTP, RFC 6238) after the password. A privileged account without MFA sets it up during that same login, so there is no admin session without a second factor. See below. |
| Suspend and roles (#422) | `people.py`, for the admin's people page. **Suspending** turns `is_active` off and ends every session; nothing is deleted, and restoring brings it back (a deleted account has `deleted_at`). **Instructor role:** needs the person's own confirmed email and no children under the account; every session ends, and the next login sets up the second step. `open_instructor` makes or changes the account behind an emailed link (#482). **Admin accounts** can't be changed or created from the panel: an operator does it. |
| Roles | `student`, `instructor`, `admin`; `require_role(...)` dependency. Tokens from another tenant are rejected. |
| Data export | `GET /me/export` downloads everything we hold about the caller as one JSON file (PDPL access right, #159). Each module adds its own section through `core/privacy.py`. No password hash, MFA secret or token is ever included. |
| Account deletion | `POST /me/delete` with the current password erases the account (PDPL erasure right, #159). The row is anonymised, not deleted, so orders keep their foreign key for tax records. Staff accounts are refused (`409 staff_account`). See below. |
| Retention | The worker purges old sign-in records (`auth.purge_old_records`, hourly) after `RETENTION_SIGN_IN_DAYS`, and used one-time tokens 7 days after expiry. |

## Public interface
HTTP (see `/docs`):

| Method and path | Purpose |
| --- | --- |
| `POST /auth/signup` | Create an account (202) |
| `POST /auth/verify` | Confirm email with token |
| `POST /auth/verify/resend` | Resend verification (202) |
| `POST /auth/login` | Log in; sets cookies, or answers `{"mfa": "verify" \| "setup", "mfa_token"}` with no cookies when a second step is needed |
| `GET /auth/methods` | Is Google sign-in on? |
| `GET /auth/google/start` | Redirects the browser to Google (`locale`, `next`, `sign_out_oldest`) |
| `GET /auth/google/callback` | Google returns here; sets cookies and redirects to `next`, or to `/login?google=<reason>` |
| `POST /auth/mfa/setup` | New authenticator secret, `otpauth://` URI and QR code (SVG data URI) for an `mfa_token` |
| `POST /auth/mfa/enable` | First code turns MFA on; returns 10 recovery codes (shown once) and sets cookies |
| `POST /auth/mfa/verify` | Code or recovery code; sets cookies |
| `POST /auth/mfa/start` | Begin the second step while logged in, with the password again; answers like a login that needs it (#402) |
| `POST /auth/mfa/disable` | Turn the second step off with the password and a code (204); every session ends. Refused for admins and instructors |
| `POST /auth/refresh` | Rotate tokens |
| `POST /auth/logout` | End this session |
| `POST /auth/logout-all` | End all sessions (CSRF header required) |
| `GET /me/sign-ins` | The caller's live sessions, last used first; no token and no IP address |
| `DELETE /me/sign-ins/{id}` | End one of them (204; needs CSRF header); 404 for anybody else's |
| `DELETE /me/sign-ins` | End all except this one (204; needs CSRF header) |
| `POST /auth/password-reset` | Email a reset link (202) |
| `POST /auth/password-reset/confirm` | Set a new password |
| `POST /auth/password/change` | Change the password with the current one (204; needs CSRF header) |
| `POST /auth/email/change` | Ask for another email, with the password (202; needs CSRF header) |
| `POST /auth/email/confirm` | Finish it with the token from the link (204) |
| `GET /me` | Current user's profile |
| `GET /me/export` | Download my data as JSON (`Content-Disposition: attachment`; 5 per hour) |
| `POST /me/delete` | Delete my account with the current password (204; needs CSRF header; clears cookies) |

Python, for other modules' routers: `CurrentUser`, `Principal`, `require_role`, `enforce_rate_limit` from `deps.py`.

## Connections
- **Publishes:** `auth.verification_requested`, `auth.password_reset_requested`, `auth.password_changed`, `auth.new_email_requested`, `auth.email_change_announced` (see the [events catalogue](../../../../../../docs/architecture/events.md)), which `notifications` turns into emails.
- **Depends on:** `edurima.core` (db, tenancy, errors, queue outbox, cache/rate limiter, config); the HIBP range API.
- **Used by:** every module with protected endpoints (through `deps.py`).

## Data
| Table | Contents |
| --- | --- |
| `users` | Accounts: unique case-insensitive email per tenant, argon2id hash (empty for Google-only accounts), `google_sub`, role, locale, verification and MFA fields, `deleted_at` (account erased, #159) |
| `auth_one_time_tokens` | Hashed tokens of email links (verification, reset, first or another email) with expiry, `used_at` and, for a change of address, `email` |
| `auth_refresh_tokens` | Hashed refresh tokens, `family_id` (session), `replaced_at`, `revoked_at`, user agent, IP, `country` (from Cloudflare, #168), `mfa` (session passed the second step), `browser_hash` (recognises the browser for this account, #468) |
| `auth_mfa_recovery_codes` | SHA-256 of each one-time recovery code, `used_at` |

## Configuration
| Variable | Default | Meaning |
| --- | --- | --- |
| `JWT_SECRET` | dev-only value | HS256 signing secret; production refuses weak or default values |
| `ACCESS_TOKEN_MINUTES` | `15` | Access token lifetime |
| `REFRESH_TOKEN_DAYS` | `30` | Student session lifetime (sliding) |
| `STAFF_SESSION_HOURS` | `12` | Admin and instructor session lifetime, from login (absolute) |
| `MAX_DEVICES` | `2` | Live sessions a student may have at once (#168) |
| `SHARING_ALERT_IPS` | `6` | Distinct IPs in 24 hours that raise the account-sharing alert |
| `SHARING_ALERT_COUNTRIES` | `3` | Distinct countries in 24 hours that raise the account-sharing alert |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | unset | Google OAuth client; sign-in with Google is off while either is empty |
| `GOOGLE_REDIRECT_URI` | `http://localhost:8000/auth/google/callback` | This API's callback, exactly as registered with Google; https in production |
| `COOKIE_SECURE` | `true` | HTTPS-only cookies (must be true in production) |
| `COOKIE_DOMAIN` | unset | e.g. `.edurima.com` to share cookies between learn. and api. |
| `TRUST_PROXY_HEADERS` | `false` | Use `CF-Connecting-IP` and `CF-IPCountry` behind Cloudflare |
| `HIBP_ENABLED` | `true` | Breached-password check |
| `RETENTION_SIGN_IN_DAYS` | `365` | Days to keep ended sign-in records (IP, device, country) |
| `RETENTION_QUEUE_DAYS` | `30` | Days to keep finished jobs and published events (see `core/queue`) |
| `MFA_ENCRYPTION_KEY` | dev-only value | Key that encrypts TOTP secrets at rest (AES-GCM); production refuses the default. Changing it makes stored secrets unreadable, so every MFA user must be reset. |

## How to test
`uv run pytest tests/modules/test_auth.py tests/test_passwords.py` (needs PostgreSQL). The tests cover enumeration resistance, verification, cookie flags, CSRF, roles, foreign and tampered tokens, rotation, replay revocation, the multi-tab race, logout, password reset, change password, rate limiting, the device limit and the account-sharing alert. `tests/modules/test_mfa.py` covers the RFC test vectors, clock drift, code replay, secret encryption, forced setup for admins, recovery codes and old sessions of promoted accounts. `tests/modules/test_sign_ins.py` covers the list of sign-ins and the email about a new browser. `tests/modules/test_change_email.py` covers changing the email. `tests/modules/test_privacy.py` covers the export, account deletion and the retention purges.

## Profile (#226)
`PATCH /me` lets the caller change their own `full_name` and `locale` (language of emails and notifications; sign-up asks for it, Arabic by default). Only the fields sent are changed. Role, email and status can't be edited here. Cookie requests need the CSRF header.

## Two-step sign-in (#149)
- **Flow:** password OK, then instead of cookies the API returns a 10-minute `mfa_token` (a JWT with its own audience, useless as an access token). The web asks for the code, or shows the setup step (QR, manual key, then recovery codes once).
- **Codes:** SHA-1, 30-second steps, 6 digits, ±1 step of clock drift. The last used step is stored (`users.mfa_last_step`), so a code can't be replayed, even within its window.
- **Secret storage:** AES-GCM with `MFA_ENCRYPTION_KEY`, with the user id as associated data, so a secret copied onto another account doesn't decrypt.
- **Recovery codes:** 10 codes of 16 characters, stored as SHA-256, each usable once; spaces, dashes and case don't matter. Enabling again replaces them.
- **Sessions:** the access token carries `mfa: true` and the refresh family remembers it. An admin or instructor token without it gets `401`, and refreshing an older session without it (say, a student promoted to admin) ends that session.
- **From the settings page (#402):** any account with its own email and password can turn it on or off. `/auth/mfa/start` asks for the password again and returns the same `mfa_token` as a login. Turning it on ends every session that had only the password; turning it off ends them all. Both send the owner an email (`auth.second_step_changed`).
- **Pages that need it:** `require_second_step(principal)` answers `403 second_step_needed` to a session with only a password. The staff of organisations need it (`organisations/permissions.py`).
- **Rate limits:** 20 attempts a minute per IP and 10 an hour per account on the MFA endpoints; 5 passwords in 15 minutes on `start` and `disable`.
- **Lost phone and codes:** after checking identity out of band, an operator runs `uv run python scripts/reset_mfa.py someone@example.com` (inside the API pod in production). MFA is turned off, the codes are deleted and every session ends; an admin or instructor sets it up again at the next login, the staff of an organisation before its pages open.

## Sign in with Google (#82)
Code in `google.py` (rules) and `edurima/adapters/google.py` (protocol). Authorization code flow with PKCE.

- **State, nonce and PKCE verifier** are random and live for 10 minutes in a signed, HttpOnly cookie sent only to `/auth/google`. The callback works once and only in the browser that started it, so a prepared link cannot log someone into another account.
- **ID token:** the signature (RS256, Google's published keys), issuer, audience, expiry and nonce are all checked.
- **Linking by email** needs Google to run the mailbox: a `@gmail.com` address or a Workspace domain (`hd`). For any other address the person logs in with their password. This is Google's own guidance, because such an address may have changed hands.
- **Unverified account with the same email:** the owner gets it, and the password set before is removed. Otherwise an attacker could sign up with someone's email, wait for them to use Google, and still log in.
- **Staff** and anyone with two-step sign-in are refused (`google_staff`), so Google never replaces the second factor.
- **No password yet:** `UserOut.has_password` is false. Settings offers to set one through the password reset email. Deleting the account needs it.
- **Device limit** applies as at a password login.

No OAuth library: the flow is two HTTP calls, and PyJWT was already a dependency. Setup steps are in `docs/runbooks/google-sign-in.md`.

## Device limit and account sharing (#168)
- **What counts as a device:** a live session, that is a refresh-token family whose current token is neither revoked nor expired. Its "last use" is when its current token was issued (the last login or refresh), so the oldest one is the least recently used.
- **Race safety:** the user row is locked (`SELECT ... FOR UPDATE`) while counting, so two logins at the same moment can't both take the last slot.
- **Order:** the limit is checked after the password is proven and before any MFA step, so a wrong password never reveals the limit.
- **Known limit:** a signed-out device keeps its access token until it expires (15 minutes at most), because access tokens are stateless. Its next refresh fails.
- **Alert tuning:** mobile networks change IP often, so the IP threshold is high. The country count is the stronger signal; it needs `TRUST_PROXY_HEADERS` (Cloudflare), otherwise the country is not recorded.

## Where I'm signed in, and new browsers (#468)
- **How a browser is recognised:** each sign-in gives it a random value in the cookie `edurima_browser` (HttpOnly, sent to `/auth` only, kept as long as sign-in records). It opens nothing. The database holds a hash of it together with the account id, so one browser can't be linked across accounts.
- **When we write:** the browser has no earlier sign-in to the account on record. The first sign-in ever is silent. Private windows and cleared cookies count as new browsers.
- **Who gets it:** the owner; the guardian for a child's account, in the guardian's language. An account without an address (made by a school) gets nothing.
- **Flood limit:** `NOTICES_PER_DAY` (5) new browsers per account in 24 hours; more stay silent.
- **Names** come from the user agent, which a browser can fake: they help the owner, they decide nothing. An iPad calls itself a Mac by default.
- **Known limit:** an ended session keeps its access token until it expires (15 minutes at most), as with the device limit.

## Data export and account deletion (#159)
- **Registry:** each module that stores personal data has a `privacy.py` with `@personal_data_exporter("section")` and, when it needs to act on deletion, `@personal_data_eraser("name")` (see `core/privacy.py`). `edurima/handlers.py` `register_privacy_modules()` imports them at start-up, so `auth` never imports another business module.
- **Deletion order:** check password, lock the row, run every module eraser (for example the waitlist frees held seats), delete refresh tokens, one-time tokens and recovery codes, purge queued jobs and events that carry the email, then anonymise the row: email `deleted-<random>@deleted.edurima.com`, empty name, no phone, no password hash, inactive, MFA cleared, `deleted_at` set.
- **What stays:** orders and payments, without name or email, for tax and accounting law. Backups age out within 90 days.
- **Process and PDPL checklist:** [`docs/security/privacy.md`](../../../../../../docs/security/privacy.md).
