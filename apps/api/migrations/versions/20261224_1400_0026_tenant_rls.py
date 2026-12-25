"""Row-level security on every tenant-owned table (#37).

PostgreSQL shows a transaction only the rows of the tenant it names. The
application must name it (``core.db.rls``), so on a running system the release
that does that goes out before this migration.

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-24 14:00:00
"""

from alembic import op

from edurima.core.db.rls import disable_rls, enable_rls

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | None = None
depends_on: str | None = None

# Not "jobs" and "outbox_events": the queue works for every tenant.
TABLES = (
    "audit_log",
    "auth_mfa_recovery_codes",
    "auth_one_time_tokens",
    "auth_refresh_tokens",
    "cohort_instructors",
    "cohort_sessions",
    "cohort_waitlist",
    "cohorts",
    "coupons",
    "courses",
    "enrollments",
    "leads",
    "lesson_attachments",
    "lesson_progress",
    "lessons",
    "order_items",
    "orders",
    "series",
    "series_courses",
    "session_attendance",
    "users",
    "videos",
)


def upgrade() -> None:
    """Protect each table."""
    for table in TABLES:
        for statement in enable_rls(table):
            op.execute(statement)


def downgrade() -> None:
    """Remove the policies."""
    for table in reversed(TABLES):
        for statement in disable_rls(table):
            op.execute(statement)
