# `notifications` module

> Status: skeleton. Built in #20, #131, #132.

## Purpose
Outgoing messages: emails (through the queue), calendar invites, session reminders.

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
Planned tables: notification_log. All carry `tenant_id`.

## Configuration
(none yet)

## How to test
`uv run pytest tests/modules/notifications` (tests are added with the module).
