"""Who agreed to which legal texts, and when (#486)."""

import asyncio
import re
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from edurima.modules.auth.models import User
from edurima.modules.billing.models import Order
from edurima.modules.billing.service import order_number
from edurima.modules.terms.models import TermsRecord
from edurima.modules.terms.service import TERMS_VERSION
from tests.conftest import AGREED, requires_db
from tests.modules.test_auth import PASSWORD, _email, auth_settings, client
from tests.modules.test_billing import _buy, _db, app_settings, student
from tests.modules.test_catalog_and_seats import _make_cohort
from tests.modules.test_people import Panel, panel
from tests.modules.test_waitlist import make_student

pytestmark = requires_db

__all__ = [
    "app_settings",
    "auth_settings",
    "client",
    "make_student",
    "panel",
    "student",
]  # borrowed fixtures

LEGAL_TYPES = Path(__file__).parents[3] / "web/src/content/legal/types.ts"
OLD = {**AGREED, "version": "2020-01-01"}


def _records(user_id: UUID | str) -> list[TermsRecord]:
    """What this person agreed to, oldest first."""

    async def read(s: Any) -> list[TermsRecord]:
        query = select(TermsRecord).where(TermsRecord.user_id == UUID(str(user_id)))
        return list(await s.scalars(query.order_by(TermsRecord.id)))

    return _db(read)  # type: ignore[no-any-return]


def _count(model: Any, *where: Any) -> int:
    """How many rows match."""
    return _db(lambda s: s.scalar(select(func.count()).select_from(model).where(*where)))  # type: ignore[no-any-return]


def test_the_site_shows_the_version_that_we_record() -> None:
    """The date on the legal pages is the version in the records."""
    found = re.search(r'LEGAL_UPDATED = "([\d-]+)"', LEGAL_TYPES.read_text())
    assert found is not None and found[1] == TERMS_VERSION


def test_signing_up_needs_the_terms_in_force_and_is_recorded(client: TestClient) -> None:  # noqa: F811
    body = {"email": _email(), "password": PASSWORD, "full_name": "Mona", "old_enough": True}
    mine = User.email == body["email"]
    # Nothing ticked, then a page opened before the texts changed.
    assert client.post("/auth/signup", json=body).status_code == 422
    old = client.post("/auth/signup", json={**body, "terms": OLD})
    assert (old.status_code, old.json()["reason"]) == (409, "terms_changed")
    assert _count(User, mine) == 0

    signed = {**body, "terms": {**AGREED, "locale": "ar"}}
    assert client.post("/auth/signup", json=signed).status_code == 202
    user_id = _db(lambda s: s.scalar(select(User.id).where(mine)))
    [row] = _records(user_id)
    assert (row.place, row.documents) == ("signup", ["terms", "privacy"])
    assert (row.text_version, row.locale, row.order_id) == (TERMS_VERSION, "ar", None)
    assert row.ip_address

    # Somebody who types this address again agrees for themselves, not for its owner.
    assert client.post("/auth/signup", json=signed).status_code == 202
    assert len(_records(user_id)) == 1


def test_an_order_needs_the_terms_and_keeps_one_record(student: TestClient) -> None:  # noqa: F811
    _, cohort_id = asyncio.run(_make_cohort(seats=3))
    ordered = Order.item_id == cohort_id
    missing = student.post(
        "/checkout",
        json={"cohort_id": str(cohort_id)},
        headers={"Idempotency-Key": uuid4().hex},
    )
    assert missing.status_code == 422
    old = _buy(student, cohort_id, terms=OLD)
    assert (old.status_code, old.json()["reason"]) == (409, "terms_changed")
    assert _count(Order, ordered) == 0

    order = _buy(student, cohort_id, key="the-same-key").json()
    # A retry, and a second visit to the page, find the same order.
    assert _buy(student, cohort_id, key="the-same-key").json()["id"] == order["id"]
    assert _buy(student, cohort_id).json()["id"] == order["id"]
    [row] = [r for r in _records(student.get("/me").json()["id"]) if r.place == "checkout"]
    assert (str(row.order_id), row.documents) == (order["id"], ["terms", "refunds"])


def test_the_export_and_the_admin_show_it_and_deleting_drops_the_address(
    make_student: Any,  # noqa: F811
    panel: Panel,  # noqa: F811
) -> None:
    person = make_student()
    user_id = UUID(person.client.get("/me").json()["id"])
    _, cohort_id = asyncio.run(_make_cohort(seats=3))
    order = _buy(person.client, cohort_id).json()

    newest = person.client.get("/me/export").json()["terms_agreements"][0]
    assert (newest["order_id"], newest["text_version"]) == (order["id"], TERMS_VERSION)
    assert newest["ip_address"]

    shown = panel.get(f"/{user_id}").json()["terms"][0]
    assert shown["place"] == "checkout"
    assert shown["order_number"] == order_number(UUID(order["id"]))
    # The page has no use for the address.
    assert "ip_address" not in shown

    # The order stays after the account is deleted, and so does the proof behind it.
    assert person.client.post("/me/delete", json={"password": PASSWORD}).status_code == 204
    kept = _records(user_id)
    assert str(kept[-1].order_id) == order["id"]
    assert {r.ip_address for r in kept} == {None}
