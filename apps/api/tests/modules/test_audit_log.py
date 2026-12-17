"""Audit log of admin actions: written with the change, readable by admins, append-only (#153)."""

import asyncio
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from edurima.core.config import DEFAULT_TENANT_ID, Settings
from edurima.main import create_app
from edurima.modules.admin.service import _valid_ip, changed
from edurima.modules.auth.tokens import issue_access_token
from tests.conftest import requires_db
from tests.modules.test_billing import _buy, _db, app_settings, student  # noqa: F401
from tests.modules.test_catalog_and_seats import _make_cohort

pytestmark = requires_db


def _headers(settings: Settings, user_id: UUID) -> dict[str, str]:
    """Bearer token for an admin with a known id (so entries can be matched)."""
    token = issue_access_token(
        settings,
        user_id=user_id,
        tenant_id=DEFAULT_TENANT_ID,
        role="admin",
        session_id=uuid4(),
        mfa=True,
    )
    return {"Authorization": f"Bearer {token}", "X-Request-ID": f"audit-{uuid4().hex[:12]}"}


def _log(admin: TestClient, headers: dict[str, str], **params: str) -> list[dict[str, object]]:
    """The audit entries the admin page would show."""
    response = admin.get("/admin/audit-log", params=params, headers=headers)
    assert response.status_code == 200
    return list(response.json())


def test_only_real_addresses_are_stored() -> None:
    # The column is INET: anything that isn't an IP address is stored as empty.
    assert _valid_ip("197.34.10.2") == "197.34.10.2"
    assert _valid_ip("2001:db8::1") == "2001:db8::1"
    assert _valid_ip("testclient") is None
    assert _valid_ip("unknown") is None


def test_changed_keeps_only_differences() -> None:
    before = {"value": 10, "currency": "EGP", "kind": "fixed"}
    after = {"value": 10, "currency": None, "kind": "percent"}
    assert changed(before, after) == (
        {"currency": "EGP", "kind": "fixed"},
        {"currency": None, "kind": "percent"},
    )


def test_mark_paid_is_audited_once_with_before_after(
    student: TestClient,  # noqa: F811
    app_settings: Settings,  # noqa: F811
) -> None:
    _, cohort_id = asyncio.run(_make_cohort())
    order_id = _buy(student, cohort_id).json()["id"]
    admin_id = uuid4()
    headers = _headers(app_settings, admin_id)
    with TestClient(create_app(app_settings)) as admin:
        # Confirming twice: only the real change is logged.
        admin.post(f"/admin/orders/{order_id}/mark-paid", headers=headers)
        admin.post(f"/admin/orders/{order_id}/mark-paid", headers=headers)
        entries = _log(admin, headers, target_type="order", target_id=order_id)

    assert len(entries) == 1
    entry = entries[0]
    assert entry["action"] == "order.mark_paid"
    assert entry["actor_id"] == str(admin_id)
    assert entry["before"]["status"] == "pending"  # type: ignore[index]
    assert entry["after"]["status"] == "paid"  # type: ignore[index]
    # The request ID links the entry to the logs; the test client has no real IP address.
    assert entry["ip"] is None
    assert entry["request_id"] == headers["X-Request-ID"]


def test_price_change_records_only_changed_fields(
    app_settings: Settings,  # noqa: F811
) -> None:
    headers = _headers(app_settings, uuid4())
    slug = f"audit-{uuid4().hex[:8]}"
    with TestClient(create_app(app_settings)) as admin:
        course = admin.post(
            "/admin/courses",
            json={
                "slug": slug,
                "title_en": "Audit course",
                "title_ar": "Audit course",
                "price_egp_minor": 100000,
                "price_usd_minor": 3000,
            },
            headers=headers,
        ).json()
        admin.patch(
            f"/admin/courses/{course['id']}",
            json={"price_egp_minor": 150000, "description_en": "x" * 500},
            headers=headers,
        )
        entries = _log(admin, headers, target_type="course", target_id=course["id"])

    # Newest first: the update, then the creation.
    assert [e["action"] for e in entries] == ["course.update", "course.create"]
    update = entries[0]
    assert update["before"]["price_egp_minor"] == 100000  # type: ignore[index]
    assert update["after"]["price_egp_minor"] == 150000  # type: ignore[index]
    assert set(update["after"]) == {"description_en", "price_egp_minor"}  # type: ignore[arg-type]
    # Long texts are shortened, not copied whole.
    assert len(update["after"]["description_en"]) == 201  # type: ignore[index]


def test_pagination_and_access(
    student: TestClient,  # noqa: F811
    app_settings: Settings,  # noqa: F811
) -> None:
    headers = _headers(app_settings, uuid4())
    with TestClient(create_app(app_settings)) as admin:
        # Three coupon actions, read back two at a time.
        code = f"AUD{uuid4().hex[:6]}"
        coupon = admin.post(
            "/admin/coupons", json={"code": code, "kind": "percent", "value": 10}, headers=headers
        ).json()
        for value in (15, 20):
            admin.patch(f"/admin/coupons/{coupon['id']}", json={"value": value}, headers=headers)
        page1 = _log(admin, headers, target_id=coupon["id"], limit="2")
        page2 = _log(admin, headers, target_id=coupon["id"], limit="2", before=str(page1[-1]["id"]))

    assert [e["after"]["value"] for e in page1] == [20, 15]  # type: ignore[index]
    assert [e["action"] for e in page2] == ["coupon.create"]
    # Only what changed is logged, on both sides.
    assert page1[0]["before"] == {"value": 15} and page1[0]["after"] == {"value": 20}
    # Students can't read the log.
    assert student.get("/admin/audit-log").status_code == 403


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE audit_log SET action = 'forged' WHERE id = :id",
        "DELETE FROM audit_log WHERE id = :id",
        "TRUNCATE audit_log",
    ],
)
def test_entries_cannot_be_changed_or_removed(statement: str, app_settings: Settings) -> None:  # noqa: F811
    headers = _headers(app_settings, uuid4())
    with TestClient(create_app(app_settings)) as admin:
        code = f"RO{uuid4().hex[:6]}"
        coupon = admin.post(
            "/admin/coupons", json={"code": code, "kind": "percent", "value": 10}, headers=headers
        ).json()
        entry_id = _log(admin, headers, target_id=coupon["id"])[0]["id"]

    # The database itself refuses, whatever the app does.
    with pytest.raises(DBAPIError, match="append-only"):
        _db(lambda s: s.execute(text(statement), {"id": entry_id}))
