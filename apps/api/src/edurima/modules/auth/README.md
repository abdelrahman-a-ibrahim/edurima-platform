# `auth` module

> Status: accounts, verification, sessions, password reset, roles, rate limits, breached-password check and refresh-token reuse detection are done (#76-#81, #150, #151). Coming: TOTP MFA for admins and instructors (#149), Google sign-in (#82).

## Purpose
Who you are and what you may do: accounts, email verification, login sessions, password reset and roles. Every other module relies on this module's dependencies to protect its endpoints.

## Features
| Feature | How it works |
| --- | --- |
| Sign-up | Unverified account + verification email. Same `202` answer whether or not the email exists (no account enumeration). |
| Email verification | Single-use token (random 256-bit, stored as SHA-256), valid 48 h; a new one invalidates older ones. Login is blocked until verified. |
| Login | argon2id check; the same timing and error for unknown email and wrong password; hash upgraded automatically when parameters change. |
| Sessions | Short-lived JWT access token (15 min) + rotating opaque refresh token (30 days), both in HttpOnly cookies; refresh cookie only sent to `/auth`. |
| Refresh reuse detection | Replaying an already-rotated refresh token revokes the whole session family; a 10-second grace window tolerates two tabs refreshing at once. |
| CSRF | Double-submit: state-changing requests authenticated by cookie must send `X-CSRF-Token` equal to the `edurima_csrf` cookie. Bearer tokens (future apps) are exempt. |
| Logout / logout everywhere | Revokes this session family / all of the user's families. |
| Password reset | Single-use 30-minute link; setting a new password signs out every device and verifies the email. |
| Password rules | 10-128 characters, must not contain the email name, must not appear in known breaches (HIBP k-anonymity; fails open if HIBP is down). |
| Rate limits | Per IP and per email on sign-up, login, verify, resend and reset, shared across replicas through Valkey; `429` with `Retry-After`. |
| Roles | `student`, `instructor`, `admin`; `require_role(...)` dependency. Tokens from another tenant are rejected. |

## Public interface
HTTP (see `/docs`):

| Method and path | Purpose |
| --- | --- |
| `POST /auth/signup` | Create an account (202) |
| `POST /auth/verify` | Confirm email with token |
| `POST /auth/verify/resend` | Resend verification (202) |
| `POST /auth/login` | Log in; sets cookies |
| `POST /auth/refresh` | Rotate tokens |
| `POST /auth/logout` | End this session |
| `POST /auth/logout-all` | End all sessions (CSRF header required) |
| `POST /auth/password-reset` | Email a reset link (202) |
| `POST /auth/password-reset/confirm` | Set a new password |
| `GET /me` | Current user's profile |

Python, for other modules' routers: `CurrentUser`, `Principal`, `require_role`, `enforce_rate_limit` from `deps.py`.

## Connections
- **Publishes:** `auth.verification_requested`, `auth.password_reset_requested` (see the [events catalogue](../../../../../../docs/architecture/events.md)), which `notifications` turns into emails.
- **Depends on:** `edurima.core` (db, tenancy, errors, queue outbox, cache/rate limiter, config); the HIBP range API.
- **Used by:** every module with protected endpoints (through `deps.py`).

## Data
| Table | Contents |
| --- | --- |
| `users` | Accounts: unique case-insensitive email per tenant, argon2id hash, role, locale, verification and MFA fields |
| `auth_one_time_tokens` | Hashed verification and reset tokens with expiry and `used_at` |
| `auth_refresh_tokens` | Hashed refresh tokens, `family_id` (session), `replaced_at`, `revoked_at`, user agent, IP |

## Configuration
| Variable | Default | Meaning |
| --- | --- | --- |
| `JWT_SECRET` | dev-only value | HS256 signing secret; production refuses weak or default values |
| `ACCESS_TOKEN_MINUTES` | `15` | Access token lifetime |
| `REFRESH_TOKEN_DAYS` | `30` | Refresh token lifetime |
| `COOKIE_SECURE` | `true` | HTTPS-only cookies (must be true in production) |
| `COOKIE_DOMAIN` | unset | e.g. `.edurima.com` to share cookies between learn. and api. |
| `TRUST_PROXY_HEADERS` | `false` | Use `CF-Connecting-IP` behind Cloudflare |
| `HIBP_ENABLED` | `true` | Breached-password check |

## How to test
`uv run pytest tests/modules/test_auth.py tests/test_passwords.py` (needs PostgreSQL). The tests cover enumeration resistance, verification, cookie flags, CSRF, roles, foreign and tampered tokens, rotation, replay revocation, the multi-tab race, logout, password reset and rate limiting.

## Profile (#226)
`PATCH /me` lets the caller change their own `full_name` and `locale` (language of emails and notifications; sign-up asks for it, Arabic by default). Only the fields sent are changed. Role, email and status can't be edited here. Cookie requests need the CSRF header.
