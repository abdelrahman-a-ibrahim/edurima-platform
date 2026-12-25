"""People of an organisation: joining, leaving, and accounts a school makes (#382).

The router has already checked who is asking (``permissions``). Whatever adds a
student locks the agreement first and counts the seats after (``seats``).
"""

import secrets
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import Settings
from edurima.core.errors import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from edurima.core.logging import get_logger
from edurima.core.queue.jobs import drop_queued, enqueue_job
from edurima.core.tenancy import current_tenant
from edurima.modules.auth import managed
from edurima.modules.auth.service import get_user_contact
from edurima.modules.family import places
from edurima.modules.family.service import OLDEST, add_birth_dates, age_on, birth_dates, today
from edurima.modules.organisations.agreements import get_agreement, list_agreements
from edurima.modules.organisations.classes import CONSENT_VERSION, check_open
from edurima.modules.organisations.dates import state_of
from edurima.modules.organisations.models import (
    ClassMember,
    Organisation,
    OrganisationClass,
    OrganisationInvitation,
    OrganisationMember,
    Role,
)
from edurima.modules.organisations.permissions import Access
from edurima.modules.organisations.schemas import (
    AcceptIn,
    CredentialsOut,
    InviteIn,
    MyInvitationOut,
    MyOrganisationOut,
    NewAccountsIn,
)
from edurima.modules.organisations.seats import check_room

log = get_logger(__name__)
INVITATION_DAYS = 30
INVITATION_EMAIL = "notifications.send_organisation_invitation"
# A school's students: from the youngest we teach to the end of secondary school.
YOUNGEST, OLDEST_AT_SCHOOL = 9, 20
# Letters and digits nobody mixes up when reading them from paper.
LETTERS, DIGITS = "abcdefghjkmnpqrstuvwxyz", "23456789"


# --- Members ---------------------------------------------------------------------------------
async def _member(
    session: AsyncSession, organisation_id: UUID, user_id: UUID, role: Role
) -> OrganisationMember:
    """The person's membership in this role, added if needed."""
    found: OrganisationMember | None = await session.scalar(
        insert(OrganisationMember)
        .values(
            tenant_id=current_tenant(),
            organisation_id=organisation_id,
            user_id=user_id,
            role=role,
        )
        # Touches the row, so that it is returned also when it exists.
        .on_conflict_do_update(
            index_elements=["organisation_id", "user_id", "role"],
            set_={"updated_at": func.now()},
        )
        .returning(OrganisationMember)
    )
    assert found is not None  # noqa: S101 - an upsert always returns its row
    return found


async def _put_in_class(session: AsyncSession, class_id: UUID, member_ids: set[UUID]) -> None:
    """Add members to a class; who is already there stays."""
    tenant = current_tenant()
    await session.execute(
        insert(ClassMember)
        .values([{"tenant_id": tenant, "class_id": class_id, "member_id": m} for m in member_ids])
        .on_conflict_do_nothing()
    )


async def get_member(
    session: AsyncSession, organisation_id: UUID, member_id: UUID
) -> OrganisationMember:
    """One member of this organisation, locked for a change.

    Raises:
        NotFoundError: Nobody by this id here.
    """
    found = await session.scalar(
        select(OrganisationMember)
        .where(
            OrganisationMember.tenant_id == current_tenant(),
            OrganisationMember.organisation_id == organisation_id,
            OrganisationMember.id == member_id,
        )
        .with_for_update()
    )
    if found is None:
        raise NotFoundError()
    return found


async def add_to_class(
    session: AsyncSession, found: OrganisationClass, member_ids: list[UUID]
) -> None:
    """Put people of the organisation in one more class.

    Raises:
        NotFoundError: One of them doesn't belong to the organisation.
        ConflictError: ``no_seats`` or ``agreement_not_active``.
    """
    agreement = await get_agreement(session, found.agreement_id)
    check_open(agreement)
    wanted = set(member_ids)
    known = await session.scalars(
        select(OrganisationMember.id).where(
            OrganisationMember.tenant_id == current_tenant(),
            OrganisationMember.organisation_id == found.organisation_id,
            OrganisationMember.id.in_(wanted),
        )
    )
    if set(known) != wanted:
        raise NotFoundError()
    await _put_in_class(session, found.id, wanted)
    await check_room(session, agreement)


async def remove_from_class(session: AsyncSession, class_id: UUID, member_id: UUID) -> None:
    """Take somebody out of a class. They stay in the organisation."""
    await session.execute(
        delete(ClassMember).where(
            ClassMember.tenant_id == current_tenant(),
            ClassMember.class_id == class_id,
            ClassMember.member_id == member_id,
        )
    )


async def remove_member(session: AsyncSession, access: Access, member_id: UUID) -> None:
    """Take somebody out of the organisation; an account the school made is erased.

    Raises:
        ConflictError: Managers can't remove themselves (``yourself``).
    """
    member = await get_member(session, access.organisation.id, member_id)
    if member.user_id == access.user_id and member.role == "manager":
        raise ConflictError("Ask another manager to do this.", reason="yourself")
    user_id, role = member.user_id, member.role
    await session.delete(member)
    await session.flush()
    account = (await managed.get_accounts(session, {user_id})).get(user_id)
    if role == "student" and account is not None and account.school_account:
        # Nobody else answers for this account, and nobody else can open it.
        await managed.erase_child(session, account)
    log.info("organisation_member_removed", user_id=str(user_id), by=str(access.user_id))


async def places_of(session: AsyncSession, user_id: UUID) -> list[tuple[UUID, str, str]]:
    """Every organisation the person belongs to: id, name and role (admin page, #422)."""
    rows = await session.execute(
        select(Organisation.id, Organisation.name, OrganisationMember.role)
        .join(OrganisationMember, OrganisationMember.organisation_id == Organisation.id)
        .where(Organisation.tenant_id == current_tenant(), OrganisationMember.user_id == user_id)
        .order_by(Organisation.id, OrganisationMember.role)
        .distinct()
    )
    return [(row.id, row.name, row.role) for row in rows]


async def my_organisations(session: AsyncSession, user_id: UUID) -> list[MyOrganisationOut]:
    """Where the caller manages or teaches."""
    rows = await session.execute(
        select(Organisation, func.bool_or(OrganisationMember.role == "manager").label("manager"))
        .join(OrganisationMember, OrganisationMember.organisation_id == Organisation.id)
        .where(
            Organisation.tenant_id == current_tenant(),
            Organisation.archived.is_(False),
            OrganisationMember.user_id == user_id,
            OrganisationMember.role != "student",
        )
        .group_by(Organisation.id)
        .order_by(Organisation.id)
    )
    return [
        MyOrganisationOut(id=o.id, name=o.name, org_type=o.org_type, manager=manager)
        for o, manager in rows
    ]


# --- Invitations -----------------------------------------------------------------------------
async def invite(session: AsyncSession, settings: Settings, access: Access, body: InviteIn) -> None:
    """Invite people by email. Inviting somebody again sends a new email and more days.

    Raises:
        BadRequestError: A student without a class (``class_missing``).
        NotFoundError: The class belongs to somebody else.
        ConflictError: ``no_seats``, ``no_staff_places`` or ``agreement_not_active``.
    """
    organisation, tenant = access.organisation, current_tenant()
    if body.role == "student" and body.class_id is None:
        raise BadRequestError("Choose a class.", reason="class_missing")
    found = agreement = None
    # A manager belongs to the whole organisation, whatever the request says.
    class_id = None if body.role == "manager" else body.class_id
    if class_id is not None:
        found = await session.scalar(
            select(OrganisationClass).where(
                OrganisationClass.tenant_id == tenant,
                OrganisationClass.id == class_id,
                OrganisationClass.organisation_id == organisation.id,
            )
        )
        if found is None:
            raise NotFoundError()
        agreement = await get_agreement(session, found.agreement_id)
        check_open(agreement)

    expires_at = datetime.now(UTC) + timedelta(days=INVITATION_DAYS)
    people = {(str(p.email).lower(), p.full_name) for p in body.people}
    invited = await session.execute(
        insert(OrganisationInvitation)
        .values(
            [
                {
                    "tenant_id": tenant,
                    "organisation_id": organisation.id,
                    "class_id": class_id,
                    "email": email,
                    "role": body.role,
                    "full_name": full_name,
                    "expires_at": expires_at,
                }
                for email, full_name in people
            ]
        )
        .on_conflict_do_update(
            constraint="uq_organisation_invitations_person", set_={"expires_at": expires_at}
        )
        .returning(
            OrganisationInvitation.id,
            OrganisationInvitation.email,
            OrganisationInvitation.full_name,
        )
    )
    sent = invited.all()
    if agreement is not None:
        await check_room(session, agreement)
    elif body.role == "manager":
        # Managers count in every agreement that is ahead or running, locked in one order.
        for other in sorted(await list_agreements(session, {organisation.id}), key=lambda a: a.id):
            if state_of(other) in ("upcoming", "running"):
                await session.refresh(other, with_for_update=True)
                await check_room(session, other)

    # We don't know the language of somebody new: the inviter's is the best guess.
    contact = await get_user_contact(session, access.user_id)
    locale = contact.locale if contact else "ar"
    for invitation_id, email, full_name in sent:
        # An older email of the same invitation may still be waiting for its day (#414).
        await _forget_email(session, invitation_id)
        await enqueue_job(
            session,
            INVITATION_EMAIL,
            {
                "invitation_id": str(invitation_id),
                "email": email,
                "locale": locale,
                "name": full_name,
                "role": body.role,
                "org_type": organisation.org_type,
                "organisation": organisation.name,
                "class_name": found.name if found else "",
                "expires_at": expires_at.isoformat(),
                "link": f"{settings.web_base_url}/{locale}/join",
            },
            tenant_id=tenant,
        )


async def _forget_email(session: AsyncSession, invitation_id: UUID) -> None:
    """Don't send the email of an invitation if it is still waiting."""
    await drop_queued(session, INVITATION_EMAIL, {"invitation_id": str(invitation_id)})


async def cancel_invitation(
    session: AsyncSession, organisation_id: UUID, invitation_id: UUID
) -> None:
    """Take an invitation back; its seat is free again."""
    await session.execute(
        delete(OrganisationInvitation).where(
            OrganisationInvitation.tenant_id == current_tenant(),
            OrganisationInvitation.organisation_id == organisation_id,
            OrganisationInvitation.id == invitation_id,
        )
    )
    await _forget_email(session, invitation_id)


async def _my_email(session: AsyncSession, user_id: UUID) -> str:
    """The caller's own, proven address; empty for a child's or a school's account."""
    account = (await managed.get_accounts(session, {user_id})).get(user_id)
    if account is None or account.email is None or account.email_verified_at is None:
        return ""
    return account.email


async def my_invitations(session: AsyncSession, user_id: UUID) -> list[MyInvitationOut]:
    """Invitations sent to the caller's email."""
    email = await _my_email(session, user_id)
    if not email:
        return []
    rows = await session.execute(
        select(OrganisationInvitation, Organisation, OrganisationClass.name)
        .join(Organisation, Organisation.id == OrganisationInvitation.organisation_id)
        .outerjoin(OrganisationClass, OrganisationClass.id == OrganisationInvitation.class_id)
        .where(
            OrganisationInvitation.tenant_id == current_tenant(),
            OrganisationInvitation.email == email,
            OrganisationInvitation.expires_at > datetime.now(UTC),
            Organisation.archived.is_(False),
        )
        .order_by(OrganisationInvitation.id)
    )
    known = user_id in await birth_dates(session, {user_id})
    return [
        MyInvitationOut(
            id=i.id,
            organisation_name=o.name,
            org_type=o.org_type,
            role=i.role,
            class_name=class_name,
            full_name=i.full_name,
            ask_student=i.role == "student" and o.org_type == "school",
            ask_birth_date=i.role == "student" and o.org_type == "school" and not known,
        )
        for i, o, class_name in rows
    ]


async def _my_invitation(
    session: AsyncSession, user_id: UUID, invitation_id: UUID, *, lock: bool = True
) -> OrganisationInvitation:
    """An invitation of the caller, locked so that it is answered once.

    Raises:
        NotFoundError: Unknown, expired, or sent to another email.
    """
    email = await _my_email(session, user_id)
    query = select(OrganisationInvitation).where(
        OrganisationInvitation.tenant_id == current_tenant(),
        OrganisationInvitation.id == invitation_id,
        OrganisationInvitation.email == email,
        OrganisationInvitation.expires_at > datetime.now(UTC),
    )
    found = await session.scalar(query.with_for_update() if lock else query) if email else None
    if found is None:
        raise NotFoundError()
    return found


async def _check_own_age(
    session: AsyncSession, settings: Settings, user_id: UUID, birth_date: date | None
) -> None:
    """A school's student who joins alone is old enough to; a new date is remembered.

    Raises:
        BadRequestError: We need the birth date (``birth_date_needed``).
        NotEligibleError: Too young to join alone (``guardian_buys``), or an adult
            who should choose their child (``choose_student``).
    """
    born = (await birth_dates(session, {user_id})).get(user_id)
    if born is None and birth_date is None:
        raise BadRequestError("We need the date of birth.", reason="birth_date_needed")
    age = age_on(born or birth_date or today(), today())
    if age < settings.guardian_consent_age:
        raise places.NotEligibleError(reason="guardian_buys")
    if age > OLDEST_AT_SCHOOL:
        raise places.NotEligibleError(reason="choose_student")
    # From 18 on we have no reason to keep it.
    if born is None and birth_date is not None and age <= OLDEST:
        await add_birth_dates(session, {user_id: birth_date})


async def accept(
    session: AsyncSession, settings: Settings, user_id: UUID, invitation_id: UUID, body: AcceptIn
) -> None:
    """Join. The seat was held by the invitation, so there is always room.

    Raises:
        NotFoundError: Not the caller's invitation, or not their child.
        ConflictError: The agreement is over (``agreement_not_active``).
        BadRequestError, NotEligibleError: See ``_check_own_age``; ``stopped`` when
            the guardian took back the consent for this child.
    """
    # The agreement is locked first, as in ``invite``: the other way round could deadlock.
    invitation = await _my_invitation(session, user_id, invitation_id, lock=False)
    agreement = None
    if invitation.class_id is not None:
        found = await session.get_one(OrganisationClass, invitation.class_id)
        agreement = await get_agreement(session, found.agreement_id)
        check_open(agreement)
    invitation = await _my_invitation(session, user_id, invitation_id)
    organisation = await session.get(Organisation, invitation.organisation_id)
    if organisation is None or organisation.archived:
        raise NotFoundError()
    joins = user_id
    if invitation.role == "student":
        if body.student_id is not None and body.student_id != user_id:
            child = await managed.get_child(session, user_id, body.student_id)
            if child.awaiting_consent:
                raise places.NotEligibleError(reason="stopped")
            joins = child.id
        elif organisation.org_type == "school":
            await _check_own_age(session, settings, user_id, body.birth_date)

    member = await _member(session, organisation.id, joins, invitation.role)
    if invitation.class_id is not None:
        await _put_in_class(session, invitation.class_id, {member.id})
    await session.delete(invitation)
    await _forget_email(session, invitation.id)
    await session.flush()
    if agreement is not None:
        await check_room(session, agreement)
    log.info(
        "organisation_joined",
        organisation_id=str(organisation.id),
        user_id=str(joins),
        role=member.role,
    )


async def decline(session: AsyncSession, user_id: UUID, invitation_id: UUID) -> None:
    """Say no; the seat is free again."""
    await session.delete(await _my_invitation(session, user_id, invitation_id))
    await _forget_email(session, invitation_id)
    await session.flush()


# --- Accounts a school makes -----------------------------------------------------------------
def new_password() -> str:
    """A random password that a child can copy from paper (about 50 bits)."""
    pick = secrets.choice
    parts = [(LETTERS, 4), (DIGITS, 4), (LETTERS, 4)]
    return "-".join("".join(pick(chars) for _ in range(n)) for chars, n in parts)


async def _usernames(session: AsyncSession, wanted: list[str | None]) -> list[str]:
    """The names asked for, and free random ones where none was given.

    Raises:
        ConflictError: ``username_taken`` or ``username_twice``; ``detail`` names them.
    """
    given = [w for w in wanted if w]
    if len(set(given)) != len(given):
        twice = sorted({w for w in given if given.count(w) > 1})
        raise ConflictError("Twice in the list.", reason="username_twice", usernames=twice)
    if taken := await managed.taken_usernames(session, set(given)):
        raise ConflictError("Taken.", reason="username_taken", usernames=sorted(taken))

    def random_name() -> str:
        return "st" + "".join(secrets.choice(DIGITS) for _ in range(7))

    # Two million names: a clash is rare, and two rounds in a row rarer still.
    fresh: set[str] = set()
    while len(fresh) < len(wanted) - len(given):
        fresh.add(random_name())
        if len(fresh) == len(wanted) - len(given):
            fresh -= await managed.taken_usernames(session, fresh)
    spare = iter(fresh)
    return [w or next(spare) for w in wanted]


async def add_accounts(
    session: AsyncSession, access: Access, found: OrganisationClass, body: NewAccountsIn, ip: str
) -> list[CredentialsOut]:
    """Accounts for students without an email, with passwords shown once.

    All of them, or none.

    Raises:
        ForbiddenError: Not a school (``schools_only``): others' students have emails.
        BadRequestError: Somebody's age doesn't fit (``age_out_of_range``).
        ConflictError: ``consent_text_changed``, ``no_seats``, ``agreement_not_active``,
            or a username that is taken.
    """
    if access.organisation.org_type != "school":
        raise ForbiddenError("Only schools make accounts.", reason="schools_only")
    if body.consent.version != CONSENT_VERSION:
        raise ConflictError("The text changed.", reason="consent_text_changed")
    day = today()
    wrong = [
        s.full_name
        for s in body.students
        if not YOUNGEST <= age_on(s.birth_date, day) <= OLDEST_AT_SCHOOL
    ]
    if wrong:
        raise BadRequestError("Ages 9 to 20 only.", reason="age_out_of_range", students=wrong)
    agreement = await get_agreement(session, found.agreement_id)
    check_open(agreement)

    names = await _usernames(session, [s.username for s in body.students])
    passwords = [new_password() for _ in names]
    users = await managed.create_school_students(
        session,
        [
            (s.full_name, name, password)
            for s, name, password in zip(body.students, names, passwords, strict=True)
        ],
        locale=body.consent.locale,
    )
    await add_birth_dates(
        session, {u.id: s.birth_date for u, s in zip(users, body.students, strict=True)}
    )
    members = [
        OrganisationMember(
            tenant_id=current_tenant(),
            organisation_id=access.organisation.id,
            user_id=u.id,
            role="student",
            consent_by=access.user_id,
            consent_version=body.consent.version,
            consent_locale=body.consent.locale,
            consent_ip=ip,
        )
        for u in users
    ]
    session.add_all(members)
    await session.flush()
    await _put_in_class(session, found.id, {m.id for m in members})
    await check_room(session, agreement)
    return [
        CredentialsOut(member_id=m.id, full_name=u.full_name, username=name, password=password)
        for m, u, name, password in zip(members, users, names, passwords, strict=True)
    ]


async def reset_password(
    session: AsyncSession, access: Access, member_id: UUID, class_ids: set[UUID] | None
) -> CredentialsOut:
    """A new password for an account the school made, shown once.

    ``class_ids`` limits a teacher to the students of their own classes.

    Raises:
        NotFoundError: Not one of the students this person looks after.
        ForbiddenError: The account isn't the school's (``not_school_account``).
    """
    member = await get_member(session, access.organisation.id, member_id)
    if class_ids is not None:
        theirs = await session.scalar(
            select(ClassMember.id)
            .where(ClassMember.member_id == member.id, ClassMember.class_id.in_(class_ids))
            .limit(1)
        )
        if theirs is None:
            raise NotFoundError()
    account = (await managed.get_accounts(session, {member.user_id}))[member.user_id]
    if member.role != "student" or not account.school_account:
        raise ForbiddenError("Not a school's account.", reason="not_school_account")
    password = new_password()
    await managed.set_school_password(session, account, password)
    log.info("school_password_reset", user_id=str(account.id), by=str(access.user_id))
    return CredentialsOut(
        member_id=member.id,
        full_name=account.full_name,
        username=account.username or "",
        password=password,
    )


async def purge_invitations(session: AsyncSession) -> int:
    """Delete invitations nobody answered in time: they have names and emails."""
    gone = await session.scalars(
        delete(OrganisationInvitation)
        .where(
            OrganisationInvitation.tenant_id == current_tenant(),
            OrganisationInvitation.expires_at <= datetime.now(UTC),
        )
        .returning(OrganisationInvitation.id)
    )
    return len(gone.all())
