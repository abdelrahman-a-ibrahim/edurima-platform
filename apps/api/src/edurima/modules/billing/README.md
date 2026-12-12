# `billing` module

> Status: data model in place (#72-#74). Built in #16, #17, #19.

## Purpose
Money: orders and their state machine, coupons, checkout, the PaymentProvider port and its adapters (InstaPay, Paymob, later Paddle), webhooks and reconciliation.

## Features
- `models.py`: `Order` (item, currency, subtotal/discount/amount in minor units, provider and provider reference, idempotency key, seat-hold expiry) and `Coupon` (percent or fixed, validity window, usage limits).

## Public interface
- `service.py`: functions other modules may call (to be added).
- `router.py`: HTTP endpoints (to be added).
- `events.py`: domain events published through the outbox (to be added).

## Connections
- Depends on: `edurima.core` (config, db, tenancy, errors, logging).
- Used by: (filled in as the module is built).

## Data
`orders`: amounts must add up (`amount = subtotal - discount`); a provider reference maps to one order (webhook dedupe); `(tenant, user, idempotency_key)` unique. `coupons`: unique code per tenant (case-insensitive); value bounds enforced. All tables carry `tenant_id`.

## Configuration
(none yet)

## How to test
`uv run pytest tests/modules/billing` (tests are added with the module).
