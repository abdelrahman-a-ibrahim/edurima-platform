"""Ages, consent and children's accounts (#373).

One rule matters most: under ``GUARDIAN_CONSENT_AGE`` an account works only
while the guardian's last recorded answer is "given". ``_apply`` is the only
place that turns it into ``users.awaiting_consent``, which every login and
session refresh checks.
"""

from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import Settings
from edurima.core.errors import BadRequestError, ConflictError
from edurima.core.tenancy import current_tenant
from edurima.modules.auth import managed
from edurima.modules.auth.service import WrongPasswordError, get_user_contacts
from edurima.modules.family.models import ConsentRecord, YoungStudent
from edurima.modules.family.schemas import AdminYoungStudentOut, ChildIn, ChildOut, ConsentIn

# The section is for these ages (docs/glossary.md).
YOUNGEST, OLDEST = 9, 17
# Change it together with the text in the web dictionaries (``family.consentItems``).
# Records keep the version they were given for; the old text stays in git history.
CONSENT_VERSION = "2026-12-24.2"
MAX_CHILDREN = 10
CAIRO = ZoneInfo("Africa/Cairo")


@dataclass(frozen=True)
class Asker:
    """Who is acting, for the consent record."""

    guardian_id: UUID
    ip: str | None


def today() -> date:
    """The date where most students live (one place, so tests can move it)."""
    return datetime.now(CAIRO).date()


def age_on(birth_date: date, day: date) -> int:
    """Full years on ``day``; someone born on 29 February turns a year older on 1 March."""
    had_birthday = (day.month, day.day) >= (birth_date.month, birth_date.day)
    return day.year - birth_date.year - (0 if had_birthday else 1)


def _check_age(birth_date: date) -> int:
    """The age, if it fits the section.

    Raises:
        BadRequestError: Too young or too old (``age_out_of_range``).
    """
    age = age_on(birth_date, today())
    if not YOUNGEST <= age <= OLDEST:
        raise BadRequestError("The section is for ages 9 to 17.", reason="age_out_of_range")
    return age


async def _last_consents(session: AsyncSession, ids: set[UUID]) -> dict[UUID, ConsentRecord]:
    """Each student's last answer from their guardian."""
    rows = await session.scalars(
        select(ConsentRecord)
        .where(ConsentRecord.tenant_id == current_tenant(), ConsentRecord.student_id.in_(ids))
        .distinct(ConsentRecord.student_id)
        .order_by(ConsentRecord.student_id, ConsentRecord.id.desc())
    )
    return {row.student_id: row for row in rows}


async def _record(
    session: AsyncSession, asker: Asker, child_id: UUID, action: str, version: str, locale: str
) -> None:
    """Add one answer; answers are never changed."""
    session.add(
        ConsentRecord(
            tenant_id=current_tenant(),
            student_id=child_id,
            guardian_id=asker.guardian_id,
            action=action,
            text_version=version,
            locale=locale,
            ip_address=asker.ip,
        )
    )
    await session.flush()


async def _apply(session: AsyncSession, settings: Settings, child: managed.Account) -> None:
    """Let the child log in, or not, from their age and the last answer."""
    student = await _student(session, child.id)
    last = (await _last_consents(session, {child.id})).get(child.id)
    given = last is not None and last.action == "given"
    age = age_on(student.birth_date, today())
    # From the consent age on, only an explicit "no" stops the account.
    waiting = not given if age < settings.guardian_consent_age else last is not None and not given
    # From 18 the guardian's answer doesn't count any more (#412).
    waiting = waiting and age <= OLDEST
    await managed.set_awaiting_consent(session, child, waiting)


async def _student(session: AsyncSession, user_id: UUID) -> YoungStudent:
    """The birth date row; every child has one."""
    return (
        await session.scalars(
            select(YoungStudent).where(
                YoungStudent.tenant_id == current_tenant(), YoungStudent.user_id == user_id
            )
        )
    ).one()


def _check_version(consent: ConsentIn) -> None:
    """The guardian must have read the text in force.

    Raises:
        ConflictError: The page showed an older text (``consent_text_changed``).
    """
    if consent.version != CONSENT_VERSION:
        raise ConflictError("The consent text changed.", reason="consent_text_changed")


async def _young_child(
    session: AsyncSession, guardian_id: UUID, child_id: UUID, *, lock: bool = True
) -> managed.Account:
    """One of the guardian's children, while the guardian still decides about them.

    Raises:
        NotFoundError: Unknown, or somebody else's child.
        ConflictError: The student is 18 and decides alone (``adult_student``, #412).
    """
    child = await managed.get_child(session, guardian_id, child_id, lock=lock)
    if not await is_young(session, child.id):
        raise ConflictError("The student is an adult now.", reason="adult_student")
    return child


# --- The guardian -----------------------------------------------------------------------
async def _out(session: AsyncSession, children: list[managed.Account]) -> list[ChildOut]:
    """Children as their guardian sees them."""
    ids = {c.id for c in children}
    births = await birth_dates(session, ids)
    consents = await _last_consents(session, ids)
    day = today()
    result = []
    for child in children:
        last = consents.get(child.id)
        result.append(
            ChildOut(
                id=child.id,
                full_name=child.full_name,
                username=child.username or "",
                birth_date=births[child.id],
                age=age_on(births[child.id], day),
                adult=age_on(births[child.id], day) > OLDEST,
                active=child.is_active and not child.awaiting_consent,
                consent_at=last.created_at if last and last.action == "given" else None,
            )
        )
    return result


async def list_children(session: AsyncSession, guardian_id: UUID) -> list[ChildOut]:
    """The guardian's own children."""
    return await _out(session, await managed.list_children(session, guardian_id))


async def add_child(
    session: AsyncSession, settings: Settings, asker: Asker, body: ChildIn
) -> ChildOut:
    """Create a child's account; under the consent age it needs the guardian's agreement.

    Raises:
        BadRequestError: The age doesn't fit, or the agreement is missing.
        ConflictError: Too many children, a taken username, or an older text.
    """
    guardian = await managed.check_guardian(session, asker.guardian_id)
    age = _check_age(body.birth_date)
    if body.consent is not None:
        _check_version(body.consent)
    elif age < settings.guardian_consent_age:
        raise BadRequestError("The guardian has to agree first.", reason="consent_missing")
    if len(await managed.list_children(session, guardian.id)) >= MAX_CHILDREN:
        raise ConflictError("Too many children on one account.", reason="too_many_children")

    child = await managed.create_child(
        session,
        settings,
        guardian,
        username=body.username,
        password=body.password,
        full_name=body.full_name,
        awaiting_consent=True,
    )
    session.add(
        YoungStudent(tenant_id=current_tenant(), user_id=child.id, birth_date=body.birth_date)
    )
    if body.consent is not None:
        await _record(session, asker, child.id, "given", body.consent.version, body.consent.locale)
    await session.flush()
    await _apply(session, settings, child)
    return (await _out(session, [child]))[0]


async def change_child(
    session: AsyncSession,
    settings: Settings,
    guardian_id: UUID,
    child_id: UUID,
    *,
    full_name: str | None,
    birth_date: date | None,
) -> ChildOut:
    """Correct the name or the birth date; a younger age may need consent again."""
    child = await _young_child(session, guardian_id, child_id)
    if full_name is not None:
        child.full_name = full_name
    if birth_date is not None:
        _check_age(birth_date)
        (await _student(session, child.id)).birth_date = birth_date
        await session.flush()
        await _apply(session, settings, child)
    return (await _out(session, [child]))[0]


async def set_child_password(
    session: AsyncSession, settings: Settings, guardian_id: UUID, child_id: UUID, password: str
) -> None:
    """Give the child a new password; they are signed out everywhere.

    Allowed after 18 too, until the student takes the account over: otherwise a
    forgotten password would lock them out for good.
    """
    child = await managed.get_child(session, guardian_id, child_id)
    await managed.set_password(session, settings, child, password)


async def give_consent(
    session: AsyncSession, settings: Settings, asker: Asker, child_id: UUID, consent: ConsentIn
) -> ChildOut:
    """Record that the guardian agrees; the child can log in."""
    child = await _young_child(session, asker.guardian_id, child_id)
    _check_version(consent)
    await _record(session, asker, child.id, "given", consent.version, consent.locale)
    await _apply(session, settings, child)
    return (await _out(session, [child]))[0]


async def withdraw_consent(
    session: AsyncSession, settings: Settings, asker: Asker, child_id: UUID
) -> ChildOut:
    """Record that the guardian takes it back; the child is signed out at once."""
    child = await _young_child(session, asker.guardian_id, child_id)
    last = (await _last_consents(session, {child.id})).get(child.id)
    locale = last.locale if last else child.locale
    await _record(session, asker, child.id, "withdrawn", CONSENT_VERSION, locale)
    await _apply(session, settings, child)
    return (await _out(session, [child]))[0]


async def delete_child(
    session: AsyncSession, guardian_id: UUID, child_id: UUID, password: str
) -> None:
    """Erase the child's account and data, with the guardian's password.

    Raises:
        WrongPasswordError: It isn't the guardian's password.
    """
    guardian = await managed.check_guardian(session, guardian_id)
    if not managed.password_matches(guardian, password):
        raise WrongPasswordError()
    await managed.erase_child(session, await _young_child(session, guardian_id, child_id))


async def export_child(
    session: AsyncSession, guardian_id: UUID, child_id: UUID
) -> dict[str, object]:
    """Everything we hold about the child."""
    return await managed.export_child(
        session, await _young_child(session, guardian_id, child_id, lock=False)
    )


# --- Other modules ------------------------------------------------------------------------
async def birth_dates(session: AsyncSession, user_ids: set[UUID]) -> dict[UUID, date]:
    """The birth date of each student we know it for."""
    rows = await session.scalars(
        select(YoungStudent).where(
            YoungStudent.tenant_id == current_tenant(), YoungStudent.user_id.in_(user_ids)
        )
    )
    return {row.user_id: row.birth_date for row in rows}


async def ages_of(session: AsyncSession, user_ids: set[UUID]) -> dict[UUID, int]:
    """Today's age of each student whose birth date we know."""
    day = today()
    return {
        user: age_on(born, day) for user, born in (await birth_dates(session, user_ids)).items()
    }


def aged(youngest: int, oldest: int) -> Select[UUID]:
    """Ids of the students who are ``youngest`` to ``oldest`` today, as a query to join."""
    day = today()
    # Compared in SQL with whole years, so 29 February works like ``age_on``.
    age = func.date_part("year", func.age(day, YoungStudent.birth_date))
    return select(YoungStudent.user_id).where(
        YoungStudent.tenant_id == current_tenant(), age.between(youngest, oldest)
    )


async def add_birth_dates(session: AsyncSession, births: dict[UUID, date]) -> None:
    """Remember the birth dates of students whose accounts a school made (#382)."""
    tenant = current_tenant()
    session.add_all(
        YoungStudent(tenant_id=tenant, user_id=user, birth_date=born)
        for user, born in births.items()
    )
    await session.flush()


async def is_young(session: AsyncSession, user_id: UUID) -> bool:
    """Whether this is a student we know to be under 18 today."""
    age = (await ages_of(session, {user_id})).get(user_id)
    return age is not None and age <= OLDEST


# --- Admin --------------------------------------------------------------------------------
async def list_young(
    session: AsyncSession, *, limit: int, before_id: UUID | None
) -> list[AdminYoungStudentOut]:
    """Young students, newest first, with the guardian and the agreement in force."""
    query = select(YoungStudent).where(YoungStudent.tenant_id == current_tenant())
    if before_id is not None:
        # Pages continue from a student's id: find their place in the list.
        place = select(YoungStudent.id).where(YoungStudent.user_id == before_id)
        query = query.where(YoungStudent.id < place.scalar_subquery())
    rows = list(await session.scalars(query.order_by(YoungStudent.id.desc()).limit(limit)))
    ids = {row.user_id for row in rows}
    accounts = await managed.get_accounts(session, ids)
    contacts = await get_user_contacts(session, ids)
    consents = await _last_consents(session, ids)
    day = today()
    result = []
    for row in rows:
        account, last = accounts[row.user_id], consents.get(row.user_id)
        given = last if last and last.action == "given" else None
        result.append(
            AdminYoungStudentOut(
                id=row.user_id,
                full_name=account.full_name,
                username=account.username,
                email=contacts[row.user_id].email,
                managed=account.guardian_id is not None,
                age=age_on(row.birth_date, day),
                active=account.is_active and not account.awaiting_consent,
                consent_at=given.created_at if given else None,
                consent_version=given.text_version if given else None,
            )
        )
    return result
