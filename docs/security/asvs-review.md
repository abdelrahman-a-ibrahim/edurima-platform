# ASVS review: authentication, sessions and payments

Review for #122, done on 2026-12-17 against **OWASP ASVS 4.0.3**. Target: all of
level 1 and the level-2 items that apply to auth, session and payment flows.
Policy lives in [`docs/architecture/security.md`](../architecture/security.md).

**Result:** one HIGH finding (coupon over-use), fixed in the same PR. No open HIGH
findings. Four Medium findings and one Low have issues. Re-run this review before launch and
after any change to `modules/auth` or `modules/billing`.

## How to read this

- **Pass**: the requirement is met; the evidence column points at the code or test.
- **Gap**: not met; the finding has an issue.
- **Accepted**: not met on purpose; the reason is written down.
- **N/A**: the feature does not exist.

Paths are relative to `apps/api/src/edurima/` unless they start with `apps/`.

## Findings

| # | Severity | Finding | Status |
|---|---|---|---|
| F1 | HIGH | Coupon `max_uses` counted only paid orders. Several buyers could hold the last use at once; paying the extra order then failed the database check `used_count <= max_uses`, so a student who had paid got a 500 and no seat. | Fixed in #122: coupon row lock, pending orders count as uses, guarded increment in `mark_paid` (late payments still enroll). Tests: `test_unpaid_orders_count_toward_coupon_max_uses`, `test_late_payment_on_a_used_up_coupon_still_enrolls`. |
| F2 | Medium | Password minimum was 10 characters; ASVS 2.1.1 asks for 12. | Fixed in #250: 12 in the API and every web form. |
| F3 | Medium | No change-password flow for a logged-in user (only reset by email). | Fixed in #251 |
| F4 | Medium | Staff sessions last 30 days; L2 asks for re-authentication after 12 hours. | Fixed in #252 |
| F5 | Medium | No dependency vulnerability scan in CI. | Fixed in #253 |
| F6 | Low | Cookies can't use the `__Host-` prefix, because the API and web app share the parent domain. | Accepted: cookies are `Secure`, `HttpOnly`, `SameSite=Lax`, host-only where possible, and every unsafe request needs the CSRF header. |
| F8 | Low | No show/hide password toggle (2.1.12) and no "password changed" email (2.2.3). | Fixed in #251 |
| F7 | Info | Paymob card webhook (HMAC check, idempotency) is not built yet. | Tracked in #18; review it when it lands. |

## V2 Authentication

| ASVS | Requirement | Status | Evidence |
|---|---|---|---|
| 2.1.1 | Passwords at least 12 characters | Pass | `modules/auth/schemas.py` `PASSWORD_MIN_LENGTH`; web `src/lib/password.ts` |
| 2.1.2 | Passwords up to 128 characters allowed | Pass | `PasswordField` max_length 128 |
| 2.1.3–2.1.4 | No truncation; any Unicode allowed | Pass | argon2id hashes the full string (`modules/auth/passwords.py`) |
| 2.1.5–2.1.6 | User can change password (needs current one) | Pass | `POST /auth/password/change` on the settings page; other sessions end (#251) |
| 2.1.7 | Breached passwords refused | Pass | HIBP k-anonymity check, `modules/auth/breach.py`, `service.py` |
| 2.1.9 | No composition rules | Pass | Length and breach check only |
| 2.1.12 | User can see the password while typing | Pass | Show/Hide button on every password field (#251) |
| 2.2.1 | Anti-automation on login and recovery | Pass | `router.py`: login 20/min per IP and 5/min per email; reset 5/h per IP and 3/h per email; MFA 20/min per IP and 10/h per user |
| 2.2.3 | User told about security events | Pass | "Your password was changed" email after a change or a reset (#251) |
| 2.4.1 | Passwords stored with an approved KDF | Pass | argon2id, `modules/auth/passwords.py` |
| 2.5.1–2.5.2 | Recovery tokens are random, single use, short-lived; no secret questions | Pass | `_consume_one_time_token` in `service.py`; reset TTL in `RESET_TTL` |
| 2.5.4 | No shared or default accounts | Pass | Admin created by `scripts/seed.py` with a password from the environment |
| 2.5.6 | Recovery does not reveal whether an account exists | Pass | `/auth/password-reset` and `/auth/signup` always answer 202 |
| 2.7–2.8 | Second factor for privileged users | Pass | TOTP required for staff (#149): `modules/auth/mfa.py`, `tests/modules/test_mfa.py`; secrets encrypted with AES-GCM; codes can't be replayed; recovery codes single use |

## V3 Session management

| ASVS | Requirement | Status | Evidence |
|---|---|---|---|
| 3.1.1 | Tokens never in URLs | Pass | Access token in a header or cookie; refresh token in an `HttpOnly` cookie |
| 3.2.1 | New session token on login | Pass | `service.py` creates a new refresh session per login |
| 3.2.2–3.2.3 | Tokens random (128+ bits) and stored safely | Pass | `secrets.token_urlsafe`; refresh tokens stored as hashes |
| 3.3.1 | Logout ends the session | Pass | `logout` and `logout_everywhere` revoke refresh sessions |
| 3.3.2 | Re-authentication after 12h for L2 | Pass | Admins and instructors: `staff_session_hours = 12`, absolute from login (#252). Students keep a sliding 30 days (accepted: no staff powers) |
| 3.3.3 | Option to end all other sessions | Pass | `POST /auth/logout-all`; `DELETE /me/sign-ins` keeps this one |
| 3.3.4 | See and end one's own sessions | Pass | Settings and `GET`/`DELETE /me/sign-ins` (#468). No password is asked again to end one: ending a session gives no access |
| 3.4.1–3.4.3 | Cookies `Secure`, `HttpOnly`, `SameSite` | Pass | Cookie helpers in `modules/auth/router.py`; `COOKIE_SECURE` must be true in prod |
| 3.4.4 | `__Host-` prefix | Accepted (F6) | Shared parent domain |
| 3.5.2–3.5.3 | Signed tokens with a fixed algorithm | Pass | `modules/auth/tokens.py` decodes with `algorithms=[JWT_ALGORITHM]`; access tokens last 15 minutes |
| 3.5.x | Refresh rotation and theft detection | Pass | Rotation on every use; replaying an old token revokes the session (`refresh_token_reuse_detected`) |
| 3.7.1 | Sensitive actions need a fresh login or MFA | Pass | Admin routes need an access token with `mfa=True` |

## V4 Access control

| ASVS | Requirement | Status | Evidence |
|---|---|---|---|
| 4.1.1–4.1.3 | Server-side checks, least privilege, deny by default | Pass | Role dependencies in `modules/auth/deps.py` on every admin router |
| 4.2.1 | Object-level checks (IDOR) | Pass | Orders filtered by `user_id`: `test_orders_of_other_students_are_invisible`; join tokens need an active enrollment |
| 4.2.2 | CSRF protection | Pass | Double-submit `X-CSRF-Token` on cookie-authenticated unsafe requests |
| 4.3.x | Tenant isolation | Pass | `tenant_id` on every table and `current_tenant()` in every query |

## V5 Validation, V7 errors and logging, V8 data, V14 configuration

| ASVS | Requirement | Status | Evidence |
|---|---|---|---|
| 5.1.3 | Input validated on the server | Pass | Pydantic schemas with lengths on every field |
| 5.2.x / 5.3.3 | Output encoding in templates | Pass | Jinja `select_autoescape(["html"])` for emails; React escapes the web app |
| 5.3.4 | No SQL injection | Pass | SQLAlchemy bound parameters only |
| 7.1.1–7.1.2 | No secrets or tokens in logs | Pass | Searched `log.*(` in auth and billing: ids only |
| 7.4.1 | Generic error messages | Pass | RFC 7807 `AppError`; no stack traces in responses |
| 8.1.1 / 14.4 | Security headers and no caching of private data | Pass | `core/security.py`: CSP, HSTS, `X-Content-Type-Options`, `Referrer-Policy`, `Cache-Control: no-store` |
| 14.2.1 | Components checked for known vulnerabilities | Pass | `.github/workflows/audit.yml`: pip-audit + pnpm audit on lock changes, pushes to main and weekly (#253) |
| 14.3.2 | No debug features in production | Pass | `main.py` turns off `/docs` and OpenAPI in prod; dev MFA key refused in prod |
| 14.5.3 | CORS allow-list | Pass | `core/config.py` refuses `*` in prod |

## Payments (V11 business logic, V13 API)

| ASVS | Requirement | Status | Evidence |
|---|---|---|---|
| 11.1.1 | Steps happen in order | Pass | Order states `pending → paid / expired / cancelled`; `mark_paid` is idempotent (`test_admin_confirms_instapay_and_student_is_enrolled`) |
| 11.1.2 | Business limits enforced | Pass (after F1) | Seats: atomic `seats_taken < seat_limit` update; coupons: row lock and pending-order count |
| 11.1.4 | Anti-automation on checkout | Pass | `Idempotency-Key` required; repeat checkouts return the same order |
| 11.1.5 | Price decided by the server | Pass | `modules/billing/pricing.py`; client amount ignored (`test_checkout_holds_a_seat_with_server_side_price`) |
| 11.1.x | Seat holds expire | Pass | `expire_stale_orders`; holds never outlive booking (`test_unpaid_hold_never_outlives_booking`) |
| 13.1.x | Only admins confirm payments | Pass | `/admin/orders/{id}/mark-paid` returns 403 for students |
| 13.2.x | Webhooks verified | N/A (F7) | Paymob not built (#18) |
