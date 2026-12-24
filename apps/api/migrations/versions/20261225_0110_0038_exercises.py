"""Exercises: questions, and the tries of each student (#376).

New tables only (expand).

Revision ID: 0038
Revises: 0037
Create Date: 2026-12-25 01:10:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from edurima.core.db.rls import enable_rls

revision: str = "0038"
down_revision: str | None = "0037"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    op.create_table(
        "exercises",
        sa.Column("course_id", sa.UUID(), nullable=False),
        sa.Column("lesson_id", sa.UUID(), nullable=True),
        sa.Column("after_lecture", sa.Integer(), nullable=True),
        sa.Column("title_en", sa.String(length=160), nullable=False),
        sa.Column("title_ar", sa.String(length=160), nullable=False),
        sa.Column("max_tries", sa.Integer(), nullable=False),
        sa.Column("published", sa.Boolean(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.CheckConstraint("after_lecture >= 1", name=op.f("ck_exercises_lecture_positive")),
        sa.CheckConstraint("max_tries BETWEEN 1 AND 10", name=op.f("ck_exercises_tries_range")),
        sa.CheckConstraint(
            "num_nonnulls(lesson_id, after_lecture) <= 1", name=op.f("ck_exercises_one_place")
        ),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["courses.id"],
            name=op.f("fk_exercises_course_id_courses"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["lesson_id"],
            ["lessons.id"],
            name=op.f("fk_exercises_lesson_id_lessons"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_exercises_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_exercises")),
    )
    op.create_index(op.f("ix_exercises_course_id"), "exercises", ["course_id"], unique=False)
    op.create_index(op.f("ix_exercises_lesson_id"), "exercises", ["lesson_id"], unique=False)
    op.create_index(op.f("ix_exercises_tenant_id"), "exercises", ["tenant_id"], unique=False)
    op.create_table(
        "exercise_attempts",
        sa.Column("exercise_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("answers", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("results", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("right_count", sa.Integer(), nullable=False),
        sa.Column("total", sa.Integer(), nullable=False),
        sa.Column("closed", sa.Boolean(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["exercise_id"],
            ["exercises.id"],
            name=op.f("fk_exercise_attempts_exercise_id_exercises"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_exercise_attempts_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_exercise_attempts_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_exercise_attempts")),
        sa.UniqueConstraint(
            "user_id",
            "exercise_id",
            "number",
            name=op.f("uq_exercise_attempts_user_id_exercise_id_number"),
        ),
    )
    op.create_index(
        op.f("ix_exercise_attempts_exercise_id"), "exercise_attempts", ["exercise_id"], unique=False
    )
    op.create_index(
        op.f("ix_exercise_attempts_tenant_id"), "exercise_attempts", ["tenant_id"], unique=False
    )
    op.create_table(
        "exercise_questions",
        sa.Column("exercise_id", sa.UUID(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=8), nullable=False),
        sa.Column("prompt_en", sa.Text(), nullable=False),
        sa.Column("prompt_ar", sa.Text(), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("options", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("accepted", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("tolerance", sa.Float(), nullable=False),
        sa.Column("explanation_en", sa.Text(), nullable=False),
        sa.Column("explanation_ar", sa.Text(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "kind IN ('one', 'many', 'order', 'number', 'text')",
            name=op.f("ck_exercise_questions_kind"),
        ),
        sa.ForeignKeyConstraint(
            ["exercise_id"],
            ["exercises.id"],
            name=op.f("fk_exercise_questions_exercise_id_exercises"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_exercise_questions_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_exercise_questions")),
    )
    op.create_index(
        op.f("ix_exercise_questions_exercise_id"),
        "exercise_questions",
        ["exercise_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_exercise_questions_tenant_id"), "exercise_questions", ["tenant_id"], unique=False
    )
    # Only the tenant's own rows, enforced by PostgreSQL (#37).
    for table in ("exercises", "exercise_attempts", "exercise_questions"):
        for statement in enable_rls(table):
            op.execute(statement)


def downgrade() -> None:
    """Revert this migration."""
    op.drop_index(op.f("ix_exercise_questions_tenant_id"), table_name="exercise_questions")
    op.drop_index(op.f("ix_exercise_questions_exercise_id"), table_name="exercise_questions")
    op.drop_table("exercise_questions")
    op.drop_index(op.f("ix_exercise_attempts_tenant_id"), table_name="exercise_attempts")
    op.drop_index(op.f("ix_exercise_attempts_exercise_id"), table_name="exercise_attempts")
    op.drop_table("exercise_attempts")
    op.drop_index(op.f("ix_exercises_tenant_id"), table_name="exercises")
    op.drop_index(op.f("ix_exercises_lesson_id"), table_name="exercises")
    op.drop_index(op.f("ix_exercises_course_id"), table_name="exercises")
    op.drop_table("exercises")
