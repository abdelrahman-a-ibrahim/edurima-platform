"""The demo data for a local computer (#409): small, safe to repeat, and gone when removed."""

import asyncio
from typing import Any

import pytest
from sqlalchemy import func, select

from edurima import demo
from edurima.core.config import Settings
from edurima.modules.auth.models import User
from edurima.modules.auth.passwords import verify_password
from edurima.modules.catalog.models import Course
from edurima.modules.cohorts.models import Cohort
from edurima.modules.exercises.models import ExerciseAttempt
from edurima.modules.organisations.models import Organisation
from tests.conftest import requires_db
from tests.modules.test_auth import _ensure_default_tenant
from tests.modules.test_billing import _db

TABLES = (User, Course, Cohort, Organisation, ExerciseAttempt)


async def _counts(session: Any) -> list[int]:
    """How many rows each table has."""
    return [await session.scalar(select(func.count()).select_from(t)) for t in TABLES]


@requires_db
def test_it_is_added_once_and_taken_away_whole() -> None:
    asyncio.run(_ensure_default_tenant())
    _db(demo.remove)
    before = _db(_counts)
    assert _db(lambda s: demo.load(s, "demo-password-1")) is True
    added = [now - then for now, then in zip(_db(_counts), before, strict=True)]
    # People, course, group, school, tries: small on purpose.
    assert added == [7, 1, 1, 1, 3]
    login = select(User).where(User.email == "demo-manager@example.com")
    manager = _db(lambda s: s.scalar(login))
    assert verify_password(manager.password_hash, "demo-password-1")

    # Again: nothing changes, not even the password.
    assert _db(lambda s: demo.load(s, "demo-password-2")) is False
    _db(demo.remove)
    assert _db(_counts) == before


def test_it_refuses_a_real_server(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    staging = Settings.model_construct(edurima_env="staging")
    monkeypatch.setattr(demo, "get_settings", lambda: staging)
    assert asyncio.run(demo.main(take_away=False)) == 1
    assert "not for staging" in capsys.readouterr().err
