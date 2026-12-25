# `admin` module

> Status: the audit log is done (#153). Coming: the admin dashboard numbers (#21).

## Purpose
Admin-only endpoints that coordinate other modules through their services (never their tables), plus the audit log: a permanent record of who changed what, and when, from the admin panel.

## Features
| Feature | How it works |
| --- | --- |
| Audit log (#153) | Every admin write adds one row **in the same transaction** as the change, so a change is never saved without its entry (and a failed change leaves none). The row holds the admin (id and email at that time), the action (`order.mark_paid`, `coupon.update`, …), the target (kind and id), the changed fields before and after, the client IP and the request ID that links to the logs. |
| Only what changed | `snapshot(row, fields)` takes JSON-safe values (texts longer than 200 characters are shortened); `changed(before, after)` keeps only the fields that differ, for updates with side effects (a coupon switched to percent clears its currency). |
| Append-only | A database trigger refuses `UPDATE`, `DELETE` and `TRUNCATE` on `audit_log` for every role, the app's included. Fixing a wrong change means a new change, which is logged too. |
| People (#422) | `people_router.py`: `GET /admin/people` searches by name, email or username; `GET /admin/people/{id}` puts one person's account, groups, orders, organisations and past admin changes on one page; suspend, restore, sign out and change the role. The rules are in `auth/people.py`. |
| Places (#434) | `places.py`: `POST /admin/people/{id}/places` gives a free place in a group with a free seat or in a recorded course; `/move` moves a student to another group of the same course; `/end` closes a place no order paid for. Each needs a reason. The seat, the enrollment, the email (`notifications.send_place`) and the audit entry are one transaction. The rules of a sale hold: age, the guardian's agreement, own account (`family.places`), and never more students than seats. An admin can also place somebody after booking closed and in a running group. |
| Admin page | `GET /admin/audit-log`: newest first, filter by target kind or one target, keyset paging on the entry id (`before`), 1–200 per page (default 50). Admin role only. |

Audited today: payment confirmations, coupon create and update, course create and update, cohort create and update, lecture create, update and delete. Refunds too (#421). **New admin writes must call `record`.**

## Public interface
- `service.record(session, request, actor, *, action, target_type, target_id, before=None, after=None)`: add an entry (flushes; the caller's transaction commits it).
- `service.snapshot(row, fields)`, `service.changed(before, after)`: build `before`/`after`.
- `service.list_entries(...)`: used by the router.
- HTTP: `GET /admin/audit-log`, `GET /admin/people`, `GET /admin/people/{id}`, `POST /admin/people/{id}/suspend`, `/restore` and `/sign-out`, `PUT /admin/people/{id}/role`, `POST /admin/people/{id}/places`, `/places/move` and `/places/end`.

## Connections
- **Calls:** `auth.service` (the admin's email), `auth.deps` (roles, client IP); for the people page also `auth.people`, `billing`, `cohorts`, `learning` and `organisations`, through their services.
- **Called by:** `billing.router` (orders, coupons), `cohorts.admin_router` (courses, cohorts, lectures). These calls are listed in the import-linter `ignore_imports`.

## Data
`audit_log` (`tenant_id`, UUIDv7 `id`, `created_at`, `actor_id` with no foreign key so entries outlive deleted users, `actor_email`, `action`, `target_type`, `target_id`, `before`/`after` JSONB, `ip` INET (empty when not a real address), `request_id`). Indexes: newest first per tenant, by target, by actor. The trigger function is `audit_log_append_only()` (migration `0007`).

## Configuration
(none)

## How to test
`uv run pytest tests/modules/test_audit_log.py`: entries with before and after, one entry when a payment is confirmed twice, only changed fields, shortened texts, paging and filters, students refused, and the database refusing update, delete and truncate.

`uv run pytest tests/modules/test_people.py`: search, one person's page, suspending and restoring, signing out, roles, and who is refused (#422). `tests/modules/test_places.py`: places given, moved and ended (#434).
