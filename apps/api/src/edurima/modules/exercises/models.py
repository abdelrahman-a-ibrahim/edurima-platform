"""Exercises, their questions, and the tries of each student (#376)."""

from typing import Any, Literal, get_args
from uuid import UUID

from sqlalchemy import CheckConstraint, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from edurima.core.db.base import Base, IdMixin, TenantMixin, TimestampMixin
from edurima.core.db.types import one_of

# one: pick the right option. many: pick every right option. order: put the
# options in the right order. number and text: write the answer.
QuestionKind = Literal["one", "many", "order", "number", "text"]
QUESTION_KINDS = get_args(QuestionKind)


class Exercise(IdMixin, TimestampMixin, TenantMixin, Base):
    """A short set of questions that belongs to a course."""

    __tablename__ = "exercises"
    __table_args__ = (
        # Tied to a lesson (recorded), to a lecture (live), or to neither.
        CheckConstraint("num_nonnulls(lesson_id, after_lecture) <= 1", name="one_place"),
        CheckConstraint("after_lecture >= 1", name="lecture_positive"),
        CheckConstraint("max_tries BETWEEN 1 AND 10", name="tries_range"),
    )

    course_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("courses.id", ondelete="RESTRICT"), index=True
    )
    # Recorded courses: opens with this lesson. If the lesson is deleted, the
    # exercise stays with the course.
    lesson_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("lessons.id", ondelete="SET NULL"), index=True
    )
    # Live courses: opens in each group when its lecture with this number starts.
    after_lecture: Mapped[int | None] = mapped_column(Integer)
    title_en: Mapped[str] = mapped_column(String(160))
    title_ar: Mapped[str] = mapped_column(String(160))
    max_tries: Mapped[int] = mapped_column(Integer, default=3)
    # Students see it only when it is published.
    published: Mapped[bool] = mapped_column(default=False)


class ExerciseQuestion(IdMixin, TimestampMixin, TenantMixin, Base):
    """One question. ``accepted`` is the right answer and stays on the server."""

    __tablename__ = "exercise_questions"
    __table_args__ = (one_of("kind", QUESTION_KINDS, "kind"),)

    exercise_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("exercises.id", ondelete="CASCADE"), index=True
    )
    # 1, 2, 3 ... as shown.
    position: Mapped[int] = mapped_column(Integer)
    kind: Mapped[QuestionKind] = mapped_column(String(8))
    prompt_en: Mapped[str] = mapped_column(Text)
    prompt_ar: Mapped[str] = mapped_column(Text)
    # Code shown with the question, the same in both languages.
    code: Mapped[str] = mapped_column(Text, default="")
    # [{"id", "text_en", "text_ar"}]; the ids are random and say nothing about the answer.
    options: Mapped[list[dict[str, str]]] = mapped_column(JSONB, default=list)
    # one, many, order: option ids (in order). number: one number. text: accepted spellings.
    accepted: Mapped[list[str]] = mapped_column(JSONB, default=list)
    # number: how far from the right value still counts.
    tolerance: Mapped[float] = mapped_column(Float, default=0)
    # Shown after the last try, with the right answer.
    explanation_en: Mapped[str] = mapped_column(Text, default="")
    explanation_ar: Mapped[str] = mapped_column(Text, default="")


class ExerciseAttempt(IdMixin, TimestampMixin, TenantMixin, Base):
    """One try of one student. Never changed after it is marked."""

    __tablename__ = "exercise_attempts"
    __table_args__ = (
        # Two answers sent at the same moment can't both count as the same try.
        UniqueConstraint("user_id", "exercise_id", "number"),
    )

    exercise_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("exercises.id", ondelete="RESTRICT"), index=True
    )
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE")
    )
    number: Mapped[int] = mapped_column(Integer)
    # {question id: [what the student sent]} and {question id: right or not}.
    answers: Mapped[dict[str, Any]] = mapped_column(JSONB)
    results: Mapped[dict[str, bool]] = mapped_column(JSONB)
    right_count: Mapped[int] = mapped_column(Integer)
    total: Mapped[int] = mapped_column(Integer)
    # Nothing left to try: all right, or it was the last try. The answers are open now.
    closed: Mapped[bool] = mapped_column(default=False)
