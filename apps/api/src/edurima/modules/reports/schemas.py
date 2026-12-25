"""What a guardian reads about one child (#378).

Everything here is about that child. Nothing names or counts another student.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from edurima.modules.cohorts.attendance import LectureState


class LectureOut(BaseModel):
    """One live lecture, and whether the student was there."""

    id: UUID
    position: int
    title_en: str
    title_ar: str
    starts_at: datetime
    duration_minutes: int
    state: LectureState
    # Minutes in the room, once the lecture is over.
    minutes: int


class GroupReport(BaseModel):
    """A live course: attendance and every lecture."""

    id: UUID
    course_title_en: str
    course_title_ar: str
    name_en: str
    name_ar: str
    timezone: str
    attended: int
    # Lectures that took place since the student joined.
    held: int
    lectures: list[LectureOut]


class NextLectureOut(LectureOut):
    """The soonest lecture of all groups, with what is needed to show its time."""

    course_title_en: str
    course_title_ar: str
    timezone: str


class RecordedReport(BaseModel):
    """A recorded course and how much of it is complete."""

    id: UUID
    title_en: str
    title_ar: str
    done: int
    lessons: int
    percent: int


class ExerciseReport(BaseModel):
    """An exercise that is open, or was answered. The answers themselves stay with the student."""

    id: UUID
    title_en: str
    title_ar: str
    course_title_en: str
    course_title_ar: str
    questions: int
    # Right answers in the best try; null before the first one.
    best: int | None
    tries_used: int
    max_tries: int
    finished: bool


class PointsReport(BaseModel):
    """Points this week and altogether."""

    this_week: int
    total: int


class StudentReport(BaseModel):
    """Everything about one student's learning."""

    id: UUID
    full_name: str
    next_lecture: NextLectureOut | None
    groups: list[GroupReport]
    courses: list[RecordedReport]
    exercises: list[ExerciseReport]
    # Null while points are off, or for someone outside ages 9 to 17.
    points: PointsReport | None


class WeeklyEmailChoice(BaseModel):
    """Whether the guardian gets the weekly email."""

    wanted: bool
