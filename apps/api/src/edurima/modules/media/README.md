# `media` module

> Status: skeleton. Built in #13, #14, #163.

## Purpose
Files and video: private uploads, signed URLs, the transcoding pipeline and secure playback (phase 2).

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
Planned tables: videos, uploads. All carry `tenant_id`.

## Configuration
(none yet)

## How to test
`uv run pytest tests/modules/media` (tests are added with the module).
