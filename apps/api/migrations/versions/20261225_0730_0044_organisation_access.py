"""Institutions: private groups for classes

A live course of a class can have a private group in which we teach it (#383).

Revision ID: 0044
Revises: 0043
Create Date: 2026-12-25 07:30:00+00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0044"
down_revision: str | None = "0043"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD = "'draft', 'open', 'full', 'running', 'completed', 'cancelled'"
NEW = "'draft', 'open', 'full', 'running', 'private', 'completed', 'cancelled'"


def upgrade() -> None:
    """Allow the "private" status, and link a class's course to a group."""
    op.drop_constraint(op.f("ck_cohorts_status"), "cohorts", type_="check")
    op.create_check_constraint(op.f("ck_cohorts_status"), "cohorts", f"status IN ({NEW})")
    op.add_column("organisation_class_courses", sa.Column("cohort_id", sa.UUID(), nullable=True))
    op.create_index(
        op.f("ix_organisation_class_courses_cohort_id"), "organisation_class_courses", ["cohort_id"]
    )
    op.create_foreign_key(
        op.f("fk_organisation_class_courses_cohort_id_cohorts"),
        "organisation_class_courses",
        "cohorts",
        ["cohort_id"],
        ["id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    """Private groups go back to drafts, which nobody sees either."""
    op.drop_constraint(
        op.f("fk_organisation_class_courses_cohort_id_cohorts"),
        "organisation_class_courses",
        type_="foreignkey",
    )
    op.drop_index(
        op.f("ix_organisation_class_courses_cohort_id"), table_name="organisation_class_courses"
    )
    op.drop_column("organisation_class_courses", "cohort_id")
    op.execute("UPDATE cohorts SET status = 'draft' WHERE status = 'private'")
    op.drop_constraint(op.f("ck_cohorts_status"), "cohorts", type_="check")
    op.create_check_constraint(op.f("ck_cohorts_status"), "cohorts", f"status IN ({OLD})")
