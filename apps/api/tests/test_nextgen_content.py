"""The first NextGen courses (#372): complete, within the limits, and loaded only once."""

import asyncio
import re
from typing import Any

import pytest
from sqlalchemy import delete, select, update

from edurima.modules.catalog import young
from edurima.modules.catalog.models import Course
from edurima.modules.cohorts.young_schemas import UnitBody, YoungProfileBody
from edurima.modules.exercises.admin import list_exercises
from edurima.modules.exercises.admin_router import AdminExerciseIn
from edurima.modules.exercises.models import Exercise
from edurima.nextgen import load, load_exercises
from edurima.nextgen_content import COURSES, YoungCourseText
from edurima.nextgen_exercises import EXERCISES
from tests.conftest import requires_db
from tests.modules.test_auth import _ensure_default_tenant
from tests.modules.test_billing import _db

SLUGS = [c.slug for c in COURSES]


def test_every_age_group_and_the_secondary_track_have_both_subjects() -> None:
    for ages in ((9, 11), (12, 14), (15, 17)):
        assert {c.subject for c in COURSES if (c.age_min, c.age_max) == ages} == {
            "programming",
            "ai",
        }
    assert {c.subject for c in COURSES if c.secondary} == {"programming", "ai"}


@pytest.mark.parametrize("course", COURSES, ids=SLUGS)
def test_texts_are_complete_and_fit(course: YoungCourseText) -> None:
    pairs = [course.title, course.summary, course.description, course.needs, course.project]
    pairs += [text for unit in course.units for text in unit]
    for text in pairs:
        assert text.en.strip() and re.search("[؀-ۿ]|^Git$", text.ar), text.en
        # A group is never called "دفعة" (docs/glossary.md).
        assert "دفعة" not in text.ar
    assert max(len(course.summary.en), len(course.summary.ar)) <= 300
    assert len(course.units) >= 9
    # The same limits as the admin panel, so the owner can save them again.
    YoungProfileBody(
        subject=course.subject,  # type: ignore[arg-type]
        age_min=course.age_min,
        age_max=course.age_max,
        needs_en=course.needs.en,
        needs_ar=course.needs.ar,
        project_en=course.project.en,
        project_ar=course.project.ar,
    )
    for title, body in course.units:
        UnitBody(title_en=title.en, title_ar=title.ar, body_en=body.en, body_ar=body.ar)


def test_school_courses_say_they_are_not_official() -> None:
    for course in COURSES:
        if course.slug.startswith("secondary-"):
            assert "isn't an official" in course.description.en
            assert "وليست مقررًا رسميًا" in " ".join(course.description.ar.split())


@requires_db
def test_loading_twice_keeps_the_owners_changes() -> None:
    asyncio.run(_ensure_default_tenant())
    ours = select(Course.id).where(Course.slug.in_(SLUGS))
    _db(lambda s: s.execute(delete(Exercise).where(Exercise.course_id.in_(ours))))
    _db(lambda s: s.execute(delete(Course).where(Course.slug.in_(SLUGS))))
    assert _db(load) == SLUGS

    # Everything is a draft without a price, with its curriculum.
    course = _db(lambda s: s.scalar(select(Course).where(Course.slug == SLUGS[0])))
    assert (course.status, course.audience, course.price_egp_minor) == ("draft", "young", 0)
    assert len(_db(lambda s: young.list_units(s, course.id))) == len(COURSES[0].units)

    _db(lambda s: s.execute(update(Course).where(Course.id == course.id).values(title_en="Mine")))
    assert _db(load) == []
    title = _db(lambda s: s.scalar(select(Course.title_en).where(Course.id == course.id)))
    assert title == "Mine"


@pytest.mark.parametrize("course", COURSES, ids=SLUGS)
def test_every_course_has_a_first_exercise_the_admin_form_accepts(
    course: YoungCourseText,
) -> None:
    title, questions = EXERCISES[course.slug]
    AdminExerciseIn(title_en=title.en, title_ar=title.ar, questions=list(questions))
    assert len(questions) == 4
    for question in questions:
        assert question["explanation_en"] and re.search("[؀-ۿ]", question["explanation_ar"])
        assert re.search("[؀-ۿ]", question["prompt_ar"])


@requires_db
def test_first_exercises_are_added_once_as_drafts() -> None:
    asyncio.run(_ensure_default_tenant())

    async def twice(s: Any) -> tuple[list[str], list[str], list[Any]]:
        await load(s)
        first, again = await load_exercises(s), await load_exercises(s)
        course_id = await s.scalar(select(Course.id).where(Course.slug == SLUGS[0]))
        return first, again, await list_exercises(s, course_id)

    first, again, exercises = _db(twice)
    assert set(first) <= set(SLUGS) and again == []
    assert [e.published for e in exercises] == [False]
