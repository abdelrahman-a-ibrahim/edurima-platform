# `billing` module

> Status: skeleton. Built in #16, #17, #19.

## Purpose
Money: orders and their state machine, coupons, checkout, the PaymentProvider port and its adapters (InstaPay, Paymob, later Paddle), webhooks and reconciliation.

## Features
- (none yet)

## Public interface
- `service.py`: functions other modules may call (to be added).
- `router.py`: HTTP endpoints (to be added).
- `events.py`: domain events published through the outbox (to be added).

## Connections
- Depends on: `edurima.core` (config, db, tenancy, errors, logging).
- Used by: (filled in as the module is built).

## Data
Planned tables: orders, coupons, payment_events. All carry `tenant_id`.

## Configuration
(none yet)

## How to test
`uv run pytest tests/modules/billing` (tests are added with the module).
