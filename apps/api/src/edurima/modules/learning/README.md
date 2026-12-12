# `learning` module

> Status: data model in place (#74). Access checks are built in #128; recorded-course lessons and progress in phase 2 (#15).

## Purpose
Who may access what. An **enrollment** grants one user access to one cohort (live, phase 1) or one course (recorded, phase 2). Every access check (joining a session, watching a recording) asks this module.

## Features
- `models.py`: `Enrollment` (user, exactly one target cohort or course, status active/cancelled/refunded, source paid/manual/free, paying order).

## Public interface
- `service.py` (to be added in #100 and #128): `grant_access`, `has_access`, `revoke_access`.

## Connections
- Depends on: `edurima.core`.
- Used by: `billing` (creates an enrollment when an order is paid, via the outbox event `OrderPaid`), `cohorts` (join and recording access checks), `admin` (manual enrollments, audited).

## Data
`enrollments`: a CHECK constraint requires exactly one of `cohort_id` / `course_id`; partial unique indexes allow only one **active** enrollment per user per cohort and per course. All rows carry `tenant_id`.

## Configuration
(none)

## How to test
`uv run pytest tests/test_data_model.py`
