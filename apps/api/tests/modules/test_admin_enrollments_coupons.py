"""Admin enrollments list and CSV export, and coupon management (#115)."""

import asyncio
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import update

from edurima.core.config import Settings
from edurima.main import create_app
from edurima.modules.auth.models import User
from edurima.modules.learning.admin_router import _safe_cell
from tests.conftest import requires_db
from tests.modules.test_billing import _admin_headers, _buy, _db, app_settings, student  # noqa: F401
from tests.modules.test_catalog_and_seats import _make_cohort

pytestmark = requires_db


def test_safe_cell_neutralises_formulas() -> None:
    # Cells that a spreadsheet would run as a formula get a leading quote.
    assert _safe_cell('=HYPERLINK("x")') == '\'=HYPERLINK("x")'
    assert _safe_cell("@SUM(A1)") == "'@SUM(A1)"
    assert _safe_cell("منى أحمد") == "منى أحمد"


def test_students_cannot_see_admin_lists(student: TestClient) -> None:  # noqa: F811
    assert student.get("/admin/coupons").status_code == 403
    assert student.get(f"/admin/cohorts/{uuid4()}/enrollments").status_code == 403


def test_enrollments_list_and_excel_friendly_csv(
    student: TestClient,  # noqa: F811
    app_settings: Settings,  # noqa: F811
) -> None:
    _, cohort_id = asyncio.run(_make_cohort())
    order_id = _buy(student, cohort_id).json()["id"]
    email = student.get("/me").json()["email"]
    # An Arabic name, to prove Excel will read it.
    _db(lambda s: s.execute(update(User).where(User.email == email).values(full_name="منى أحمد")))
    headers = _admin_headers(app_settings)
    with TestClient(create_app(app_settings)) as admin:
        admin.post(f"/admin/orders/{order_id}/mark-paid", headers=headers)
        rows = admin.get(f"/admin/cohorts/{cohort_id}/enrollments", headers=headers).json()
        csv = admin.get(f"/admin/cohorts/{cohort_id}/enrollments.csv", headers=headers)

    assert [(r["email"], r["name"], r["source"]) for r in rows] == [(email, "منى أحمد", "paid")]
    assert rows[0]["order_number"] == order_id.replace("-", "")[-8:].upper()
    # UTF-8 with a byte-order mark (Excel), sent as a download.
    assert csv.content.startswith("﻿".encode())
    assert "منى أحمد" in csv.content.decode("utf-8-sig")
    assert "attachment" in csv.headers["content-disposition"]


def test_coupon_lifecycle(
    student: TestClient,  # noqa: F811
    app_settings: Settings,  # noqa: F811
) -> None:
    headers = _admin_headers(app_settings)
    code = f"EARLY{uuid4().hex[:6]}"
    _, cohort_id = asyncio.run(_make_cohort())
    with TestClient(create_app(app_settings)) as admin:

        def create(**body: object):
            return admin.post("/admin/coupons", json=body, headers=headers)

        # Validation: percent range, fixed needs a currency, codes unique (any case).
        assert (
            create(code="BAD" + code, kind="percent", value=150).json()["reason"] == "bad_percent"
        )
        assert create(code="FIX" + code, kind="fixed", value=10000).json()["reason"] == "bad_fixed"
        coupon = create(code=code, kind="percent", value=20, max_uses=10).json()
        assert coupon["used_count"] == 0 and coupon["is_active"] is True
        assert create(code=code.lower(), kind="percent", value=5).json()["reason"] == "code_taken"
        assert code in {c["code"] for c in admin.get("/admin/coupons", headers=headers).json()}

        # A student uses it and pays: it is counted, and its terms are locked.
        order = _buy(student, cohort_id, coupon_code=code).json()
        assert order["discount_minor"] > 0
        admin.post(f"/admin/orders/{order['id']}/mark-paid", headers=headers)

        def patch(body: dict[str, object]):
            return admin.patch(f"/admin/coupons/{coupon['id']}", json=body, headers=headers)

        assert patch({"value": 50}).json()["reason"] == "coupon_in_use"
        # Limits and the on/off switch stay editable.
        assert patch({"max_uses": 3}).json()["max_uses"] == 3
        assert patch({"is_active": False}).json()["is_active"] is False

    # A switched-off coupon no longer works at checkout.
    _, other_cohort = asyncio.run(_make_cohort())
    assert _buy(student, other_cohort, coupon_code=code).json()["code"] == "invalid_coupon"
