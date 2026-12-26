"""Where students send InstaPay transfers, set from the admin panel (#484)."""

import asyncio
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from edurima.core.config import Settings
from edurima.core.errors import BadRequestError
from edurima.core.queue.models import Job
from edurima.core.tenancy import reset_current_tenant, set_current_tenant
from edurima.main import create_app
from edurima.modules.admin.models import AuditEntry
from edurima.modules.auth.models import User
from edurima.modules.billing import transfers
from edurima.modules.billing.models import TransferSettings
from edurima.modules.billing.providers.registry import get_provider
from edurima.preflight import check_people_and_courses
from tests.conftest import requires_db
from tests.modules.test_audit_log import _headers
from tests.modules.test_billing import _buy, _db, app_settings, student
from tests.modules.test_catalog_and_seats import _make_cohort

__all__ = ["app_settings", "student"]
pytestmark = requires_db

PATH = "/admin/transfer-settings"
OURS = {
    "address": "academy@instapay",
    "holder": "Edurima Academy",
    "hold_hours": 24,
    "reminder_hours": 6,
}


@pytest.fixture
def admin(app_settings: Settings) -> Iterator[TestClient]:  # noqa: F811
    """An admin, and nothing set before or after."""

    async def clear(session: Any) -> None:
        await session.execute(delete(TransferSettings))

    _db(clear)
    with TestClient(create_app(app_settings), headers=_headers(app_settings, uuid4())) as client:
        yield client
    _db(clear)


def _told(address: str) -> list[dict[str, Any]]:
    """The emails to admins that name this new address."""
    query = select(Job.payload).where(
        Job.kind == "notifications.send_transfer_address_changed",
        Job.payload["address"].astext == address,
    )

    async def read(session: Any) -> list[dict[str, Any]]:
        return list(await session.scalars(query))

    return _db(read)  # type: ignore[no-any-return]


def test_orders_use_what_an_admin_set(admin: TestClient, student: TestClient) -> None:  # noqa: F811
    # Nothing is set: the page says so, and only a developer's computer still sells.
    assert admin.get(PATH).json() == {
        "address": None,
        "holder": None,
        "hold_hours": 48,
        "reminder_hours": 12,
        "open": True,
    }
    saved = admin.put(PATH, json={**OURS, "address": " Academy@InstaPay "})
    assert saved.status_code == 200 and saved.json() == {**OURS, "open": True}
    assert admin.get(PATH).json() == saved.json()

    _, cohort_id = asyncio.run(_make_cohort())
    order = _buy(student, cohort_id).json()
    how = order["payment"]["instructions"]
    assert (how["pay_to"], how["holder"]) == (OURS["address"], OURS["holder"])
    left = datetime.fromisoformat(order["expires_at"]) - datetime.now(UTC)
    assert timedelta(hours=23, minutes=55) < left <= timedelta(hours=24)

    # Changed while somebody is paying: their page shows the new address, their time stays.
    admin.put(PATH, json={**OURS, "address": "other@instapay", "hold_hours": 48})
    again = student.get(f"/orders/{order['id']}").json()
    assert again["payment"]["instructions"]["pay_to"] == "other@instapay"
    assert again["expires_at"] == order["expires_at"]


def test_every_admin_hears_about_another_address(
    admin: TestClient,
    app_settings: Settings,  # noqa: F811
) -> None:
    async def make(session: Any) -> UUID:
        user = User(
            tenant_id=app_settings.default_tenant_id,
            email=f"admin-{uuid4().hex[:10]}@example.com",
            full_name="Mona",
            role="admin",
            locale="en",
        )
        session.add(user)
        await session.flush()
        return user.id

    mona = _db(make)
    first, second = f"a{uuid4().hex[:8]}@instapay", f"b{uuid4().hex[:8]}@instapay"
    admin.put(PATH, json={**OURS, "address": first})
    admin.put(PATH, json={**OURS, "address": second})
    [mail] = [m for m in _told(second) if m["user_id"] == str(mona)]
    assert mail["old_address"] == first and mail["holder"] == OURS["holder"]
    # The times move no money: nobody is emailed.
    before = len(_told(second))
    admin.put(PATH, json={**OURS, "address": second, "hold_hours": 30})
    assert len(_told(second)) == before
    # Another name for the same address may be another account.
    admin.put(PATH, json={**OURS, "address": second, "holder": "Somebody"})
    assert len(_told(second)) > before

    async def leave(session: Any) -> None:
        await session.execute(delete(User).where(User.id == mona))

    _db(leave)


def test_a_change_is_audited_once(admin: TestClient) -> None:
    for hours in (24, 30, 30):
        admin.put(PATH, json={**OURS, "hold_hours": hours})
    row_id = _db(lambda s: s.scalar(select(TransferSettings.id)))

    async def read(session: Any) -> list[tuple[Any, Any]]:
        rows = await session.scalars(
            select(AuditEntry).where(AuditEntry.target_id == row_id).order_by(AuditEntry.id)
        )
        return [(r.before, r.after) for r in rows]

    first, second = _db(read)
    assert first[1] == {**OURS, "hold_hours": 24}
    assert second == ({"hold_hours": 24}, {"hold_hours": 30})


@pytest.mark.parametrize(
    "wrong",
    [
        {"address": ""},
        {"address": "academy"},
        {"address": "a b@instapay"},
        {"address": "x@instapay https://pay.example"},
        {"holder": " "},
        {"hold_hours": 1},
        {"hold_hours": 169},
        {"reminder_hours": -1},
        # Over half of the hold.
        {"hold_hours": 24, "reminder_hours": 13},
    ],
)
def test_a_wrong_value_is_refused(admin: TestClient, wrong: dict[str, Any]) -> None:
    assert admin.put(PATH, json={**OURS, **wrong}).status_code == 422
    assert admin.get(PATH).json()["address"] is None


def test_only_admins_see_or_change_it(admin: TestClient, student: TestClient) -> None:  # noqa: F811
    for who, status in ((student, 403), (TestClient(admin.app), 401)):
        assert who.get(PATH).status_code == status
        assert who.put(PATH, json=OURS).status_code == status


def test_production_sells_nothing_until_it_is_set(admin: TestClient) -> None:
    # model_copy skips the other production checks, which are not the subject here.
    prod = Settings().model_copy(update={"edurima_env": "prod"})

    async def provider(session: Any) -> str:
        return (await get_provider(session, "instapay", prod)).name

    with pytest.raises(BadRequestError):
        _db(provider)
    # Local development keeps working with an example.
    assert _db(lambda s: get_provider(s, "instapay", Settings())).name == "instapay"
    admin.put(PATH, json=OURS)
    assert _db(provider) == "instapay"


def test_preflight_wants_an_address(admin: TestClient) -> None:
    async def details(session: Any) -> str:
        class Same:
            async def __aenter__(self) -> Any:
                return session

            async def __aexit__(self, *_: object) -> None:
                return None

        found = await check_people_and_courses(lambda: Same())  # type: ignore[arg-type,return-value]
        return "\n".join(f"{f.status} {f.detail}" for f in found)

    assert "fail no InstaPay address" in _db(details)
    admin.put(PATH, json=OURS)
    assert "ok students transfer to academy@instapay" in _db(details)


def test_another_academy_has_its_own(admin: TestClient) -> None:
    admin.put(PATH, json=OURS)

    async def of_another(session: Any) -> Any:
        token = set_current_tenant(uuid4())
        try:
            return await transfers.saved_rules(session)
        finally:
            reset_current_tenant(token)

    assert _db(of_another) is None
